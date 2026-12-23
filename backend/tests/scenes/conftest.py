from __future__ import annotations

import pytest

from agent3d.core.runtime import REPO


@pytest.fixture(scope="session")
def _shapes(tmp_path_factory):
    return tmp_path_factory.mktemp("formas")


@pytest.fixture(autouse=True)
def _shared_cache(rt, _shapes):
    rt.jobs.cache_dir = _shapes


@pytest.fixture
def biela(rt, run):
    run("project.open", path=str(REPO / "examples" / "biela" / "biela.a3d"))
    return rt


@pytest.fixture
def job(rt, run):
    def _job(name, **params):
        info = rt.jobs.wait(run(name, **params).id, 120)
        assert info.status == "done", info.error
        return info.result

    return _job


@pytest.fixture
def fail(rt):
    def _fail(name, **params):
        res = rt.bus.execute(name, params)
        info = rt.jobs.wait(res.job.id, 60) if res.job else None
        assert info.status == "failed" if info else not res.ok, res.result
        return info.error if info else res.error

    return _fail
