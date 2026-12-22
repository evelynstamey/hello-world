import socket

import pytest

import dev


@pytest.fixture(scope="session")
def free_port():
    def find() -> int:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            return probe.getsockname()[1]

    return find


@pytest.fixture(scope="session")
def database_url(tmp_path_factory, free_port):
    with dev.postgres(tmp_path_factory.mktemp("postgres"), free_port()) as url:
        yield url
