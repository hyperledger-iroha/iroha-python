# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Exercise stream shutdown and transport errors against a local gRPC server."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from socket import socket
from threading import Event
from unittest.mock import MagicMock, Mock

import grpc
import pytest
from google.protobuf.empty_pb2 import Empty

from iroha import Iroha, IrohaCrypto, IrohaGrpc, endpoint_pb2, endpoint_pb2_grpc
from iroha.qry_responses_pb2 import BlockQueryResponse


class LocalTorii(endpoint_pb2_grpc.QueryService_v1Servicer,
                 endpoint_pb2_grpc.CommandService_v1Servicer):
    def __init__(self):
        self.started = Event()
        self.stopped = Event()
        self.submissions = []
        self.requests = []
        self.disconnect = False

    def FetchCommits(self, request, context):
        context.add_callback(self.stopped.set)
        self.started.set()
        yield BlockQueryResponse()
        self.stopped.wait(10)

    def Torii(self, request, context):
        self.submissions.append(request)
        return Empty()

    def StatusStream(self, request, context):
        self.requests.append(request.tx_hash)
        context.add_callback(self.stopped.set)
        yield endpoint_pb2.ToriiResponse(tx_status=endpoint_pb2.STATELESS_VALIDATION_SUCCESS)
        if self.disconnect:
            context.abort(grpc.StatusCode.UNAVAILABLE, 'Transport closed')
        self.stopped.wait(10)

    def Status(self, request, context):
        self.requests.append(request.tx_hash)
        return endpoint_pb2.ToriiResponse(tx_status=endpoint_pb2.COMMITTED)


@pytest.fixture
def peer():
    service = LocalTorii()
    with ThreadPoolExecutor(max_workers=2) as pool:
        server = grpc.server(pool)
        endpoint_pb2_grpc.add_QueryService_v1Servicer_to_server(service, server)
        endpoint_pb2_grpc.add_CommandService_v1Servicer_to_server(service, server)
        port = server.add_insecure_port('127.0.0.1:0')
        server.start()
        try:
            with IrohaGrpc('127.0.0.1:{}'.format(port), timeout=5) as net:
                yield service, net
        finally:
            server.stop(0).wait(5)


def test_block_generator_close_cancels_fetch(peer):
    service, net = peer
    stream = net.send_blocks_stream_query(Iroha('admin@test').blocks_query())
    with closing(stream):
        assert next(stream) == BlockQueryResponse()
    assert service.stopped.wait(2)


def test_client_close_interrupts_worker_without_polling(peer):
    service, net = peer
    stream = net.send_blocks_stream_query(Iroha('admin@test').blocks_query())
    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(list, stream)
        assert service.started.wait(2)
        net.close()
        with pytest.raises(grpc.RpcError) as error:
            worker.result(timeout=2)
        assert error.value.code() == grpc.StatusCode.CANCELLED
    assert service.stopped.wait(2)


def test_deadline_terminates_stream_without_reopening(peer):
    service, net = peer
    stream = net.send_blocks_stream_query(Iroha('admin@test').blocks_query(), timeout=0.5)
    assert next(stream) == BlockQueryResponse()
    with pytest.raises(grpc.RpcError) as error:
        next(stream)
    assert error.value.code() == grpc.StatusCode.DEADLINE_EXCEEDED
    assert service.stopped.wait(2)


def test_tx_generator_close_cancels_status_stream(peer):
    service, net = peer
    tx = Iroha('admin@test').transaction([])
    stream = net.tx_status_stream(tx)
    with closing(stream):
        assert next(stream) == ('STATELESS_VALIDATION_SUCCESS', 1, 0)
    assert service.stopped.wait(2)
    assert service.requests == [IrohaCrypto.hash(tx).hex()]


def test_interrupted_status_can_be_queried_without_resubmitting(peer):
    service, net = peer
    service.disconnect = True
    tx = Iroha('admin@test').transaction([])
    tx_hash = IrohaCrypto.hash(tx).hex()
    net.send_tx(tx)
    stream = net.tx_hash_status_stream(tx_hash)
    assert next(stream) == ('STATELESS_VALIDATION_SUCCESS', 1, 0)
    with pytest.raises(grpc.RpcError) as error:
        next(stream)
    assert error.value.code() == grpc.StatusCode.UNAVAILABLE
    assert error.value.details() == 'Transport closed'
    assert service.requests == [tx_hash]
    assert net.tx_hash_status(tx_hash, wait_for_ready=True) == ('COMMITTED', 5, 0)
    assert net.tx_status(tx) == ('COMMITTED', 5, 0)
    assert service.requests == [tx_hash] * 3
    assert service.submissions == [tx]


@pytest.mark.parametrize('timeout', [None, 0, -1, float('inf'), float('nan')])
def test_wait_for_ready_requires_finite_positive_timeout(timeout):
    with IrohaGrpc() as net:
        with pytest.raises(ValueError, match='timeout'):
            net.tx_hash_status('ab' * 32, timeout=timeout, wait_for_ready=True)


def test_offline_status_lookup_honors_the_deadline():
    # Reserve a local port without accepting connections.
    with socket() as offline:
        offline.bind(('127.0.0.1', 0))
        address = '127.0.0.1:{}'.format(offline.getsockname()[1])
        with IrohaGrpc(address, timeout=2) as net:
            with pytest.raises(grpc.RpcError) as error:
                net.tx_hash_status('ab' * 32, timeout=0.2, wait_for_ready=True)
            assert error.value.code() == grpc.StatusCode.DEADLINE_EXCEEDED


def test_status_wait_uses_supplied_deadline():
    with IrohaGrpc(timeout=25) as net:
        status = Mock(return_value=endpoint_pb2.ToriiResponse(tx_status=endpoint_pb2.MST_PENDING))
        net._command_service_stub.Status = status
        tx = Iroha('admin@test').transaction([])
        assert net.tx_status(tx, timeout=3, wait_for_ready=True) == ('MST_PENDING', 8, 0)
        status.assert_called_once_with(
            endpoint_pb2.TxStatusRequest(tx_hash=IrohaCrypto.hash(tx).hex()),
            timeout=3, wait_for_ready=True)


@pytest.mark.parametrize('blocks', [True, False])
def test_generator_close_cancels_rpc_even_while_call_is_referenced(blocks):
    call = MagicMock()
    net = IrohaGrpc()
    with closing(net._channel):
        if blocks:
            net._query_service_stub.FetchCommits = Mock(return_value=call)
            call.__iter__.return_value = [BlockQueryResponse()]
            stream = net.send_blocks_stream_query(Iroha('admin@test').blocks_query())
        else:
            net._command_service_stub.StatusStream = Mock(return_value=call)
            call.__iter__.return_value = [endpoint_pb2.ToriiResponse()]
            stream = net.tx_hash_status_stream('ab' * 32)
        next(stream)
        stream.close()
        call.cancel.assert_called_once_with()
