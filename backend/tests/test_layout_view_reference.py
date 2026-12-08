# -*- coding: utf-8 -*-
from app.services.script_analysis_flow.derived_env_ingest import (
    build_derived_environment_item,
    parse_derived_env_extract_items,
)
from app.services.script_analysis_flow.layout_view_reference import reference_orthogonals


def test_orthogonal_camera_reuses_one_cell():
    north = reference_orthogonals(0)
    assert north["mode"] == "crop" and north["labels"] == ["望北"]
    assert reference_orthogonals(360)["labels"] == ["望北"]
    assert reference_orthogonals(180)["labels"] == ["望南"]
    assert reference_orthogonals(270)["labels"] == ["望西"]


def test_oblique_camera_uses_the_two_visible_neighbours():
    between_north_and_east = reference_orthogonals(30)
    assert between_north_and_east["mode"] == "combine"
    assert between_north_and_east["labels"] == ["望北", "望东"]
    assert reference_orthogonals(135)["labels"] == ["望东", "望南"]
    assert reference_orthogonals(350)["labels"] == ["望西", "望北"]
    assert "望南" not in reference_orthogonals(30)["labels"]


def test_oblique_derived_row_keeps_its_degree_and_reference_pair():
    text = """
[DERIVED_ENV_EXTRACT_START]
[DERIVED_ENV] 名称=45度集团总裁办｜所属主环境=集团总裁办｜view_angle_from_main=45｜类型=斜角机位｜参考正角=望北、望东、望南｜生成提示=结构=这一机位粘土
[DERIVED_ENV_EXTRACT_END]
"""
    rows = parse_derived_env_extract_items(text)
    assert len(rows) == 1
    assert rows[0]["angle"] == 45
    item = build_derived_environment_item(rows[0])
    attrs = item["custom_attributes"]
    assert attrs["derived_kind"] == "oblique"
    assert attrs["view_angle_from_main"] == 45
    assert attrs["reference_views"] == "望北、望东"
    assert "望南" not in attrs["reference_views"]
    assert "截取宫格" not in item["generation_prompt_cn"]
    assert "这一机位粘土" in item["generation_prompt_cn"]


def test_orthogonal_field_still_wins_over_an_oblique_name():
    text = """
[DERIVED_ENV_EXTRACT_START]
[DERIVED_ENV] 名称=45度集团总裁办｜所属主环境=集团总裁办｜view_angle_from_main=90｜类型=第一刀
[DERIVED_ENV_EXTRACT_END]
"""
    rows = parse_derived_env_extract_items(text)
    assert rows[0]["angle"] == 90
    item = build_derived_environment_item(rows[0])
    assert item["custom_attributes"]["derived_kind"] == "first_cut"
