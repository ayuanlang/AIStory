# -*- coding: utf-8 -*-
"""Environment design must return after analyze_scene detaches the request User."""
import asyncio
from types import SimpleNamespace

from sqlalchemy.orm.exc import DetachedInstanceError

from app.services import script_analysis_flow_runner as runner


class _ExpiresAfterCall:
    """ORM-like user: id works until the shared session is released."""

    def __init__(self) -> None:
        self._id = 42
        self.username = "tester"
        self.email = None
        self.full_name = None
        self.avatar_url = None
        self.is_active = 1
        self.is_superuser = False
        self.is_authorized = False
        self.is_system = False
        self.account_status = 1
        self.email_verified = False
        self.credits = 0
        self.preferences = None
        self.dead = False

    @property
    def id(self):
        if self.dead:
            raise DetachedInstanceError(
                "Instance <User at 0x1> is not bound to a Session; "
                "attribute refresh operation cannot proceed"
            )
        return self._id


class _Query:
    def filter(self, *args, **kwargs):
        return self

    def populate_existing(self):
        return self

    def first(self):
        return None


class _Db:
    def query(self, *args, **kwargs):
        return _Query()


def test_environment_design_returns_after_user_session_closes(monkeypatch):
    user = _ExpiresAfterCall()
    scheduled = {}
    payload = {
        "environments": [
            {"name": "总裁办", "generation_prompt_cn": "开篇正文"},
        ],
        "posters": [],
    }

    async def _analyze(*args, **kwargs):
        user.dead = True
        return {"content": "", "subjects_json": payload}

    monkeypatch.setattr(
        runner,
        "build_script_analysis_retry_api_attempts",
        lambda *args, **kwargs: (1, [1]),
    )
    monkeypatch.setattr(runner, "_store_complete_design_items", lambda *args, **kwargs: ["总裁办"])
    monkeypatch.setattr(
        "app.api.routers.prompts.analyze_scene.analyze_scene",
        _analyze,
    )
    monkeypatch.setattr(
        "app.services.script_analysis_flow.environment_layout_job.schedule_opening_blender",
        lambda **kwargs: scheduled.update(kwargs),
    )

    result = asyncio.run(
        runner._run_asset_design_until_json_complete(
            node_key="asset_design_environment",
            raw_payload={
                "text": "【主环境】总裁办",
                "scene_analysis_features": {"single_entity_name": "总裁办"},
                "function_name": "script_analysis",
            },
            current_user=user,
            db=_Db(),
            node_project_id=3,
            node_episode_id=8,
        )
    )

    assert scheduled["user_id"] == 42
    assert result["subjects_json"]["environments"][0]["name"] == "总裁办"
    assert user.dead is True


def test_flow_node_snapshots_user_before_work():
    snap = runner._snapshot_user_principal(_ExpiresAfterCall())
    assert isinstance(snap, SimpleNamespace)
    assert snap.id == 42
