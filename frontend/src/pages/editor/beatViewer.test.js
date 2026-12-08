import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
    BEAT_VIEWER_NODES,
    beatOptionLabel,
    buildBeatViewerScenes,
    findNodeBeat,
    matchWorkspaceScene,
    mergePipelineSceneBlocks,
    mergeSubskillResultMaps,
    omitClearedSceneSteps,
    normalizeStoryboardShots,
    parseMergedBeatIds,
    parseNodeBeats,
    sceneWhiteModelSheets,
    shotsCoveringBeat,
    splitLayoutBeat,
    splitStagingBeat,
    WHOLE_NODE_BEAT_ID,
    withLayoutPlacementMaps,
} from './beatViewer.js';

const drama = `
[SCENE_START:EP01_SC02]
【场景名称】总裁办公室｜日·内
[BEAT_START:1]
- Beat 1｜救猫咪拍=开场画面：
陆沉推门进来。
[BEAT_END:1]
[BEAT_START:02]
~ Beat 2：
他看见桌上的合同。
[BEAT_END:02]
[SCENE_END:EP01_SC02]
`;

const staging = `
[BEAT_STREAM_START]
[BEAT_START:1]
- Beat 1：节拍=开场画面
────【建置】────
镜头在门内。
────【入戏】────
陆沉推门进来。
────【场记分析】────
开拍在场角色数=1
────【场记分析结束】────
[BEAT_END:1]
[BEAT_STREAM_END]
`;

describe('parseNodeBeats', () => {
    it('reads beat ids and keeps the body between markers', () => {
        const beats = parseNodeBeats(drama);
        assert.deepEqual(beats.map((beat) => beat.id), ['1', '2']);
        assert.match(beats[0].body, /陆沉推门进来/);
        assert.match(beats[1].title, /Beat 2/);
        assert.doesNotMatch(beats[0].body, /BEAT_START/);
    });

    it('falls back to legacy beat headings', () => {
        const beats = parseNodeBeats('- Beat 3：\n甲出剑。\n~ Beat 4：\n乙侧身。');
        assert.deepEqual(beats.map((beat) => beat.id), ['3', '4']);
        assert.match(beats[0].body, /甲出剑/);
        assert.match(beats[1].body, /乙侧身/);
    });
});

describe('splitStagingBeat', () => {
    it('keeps setup, action, and continuity notes as separate sections', () => {
        const beat = parseNodeBeats(staging)[0];
        const parts = splitStagingBeat(beat.body);
        assert.match(parts.setup, /【建置】/);
        assert.match(parts.setup, /镜头在门内/);
        assert.doesNotMatch(parts.setup, /推门进来/);
        assert.match(parts.play, /【入戏】/);
        assert.match(parts.play, /推门进来/);
        assert.match(parts.notes, /【场记分析】/);
        assert.match(parts.notes, /开拍在场角色数=1/);
        assert.doesNotMatch(parts.notes, /场记分析结束/);
    });
});

describe('buildBeatViewerScenes', () => {
    it('lists scenes, names, and the union of beat ids', () => {
        const scenes = buildBeatViewerScenes({
            EP01_SC02: { drama, staging, combat: '', framing: '' },
            EP01_SC01: {
                drama: '【场景名称】门厅｜夜·内\n- Beat 1：\n有人等候。',
            },
        });
        assert.deepEqual(scenes.map((scene) => scene.sceneId), ['EP01_SC01', 'EP01_SC02']);
        assert.equal(scenes[1].name, '总裁办公室·日·内');
        assert.deepEqual(scenes[1].beatIds, ['1', '2']);
        assert.equal(findNodeBeat(scenes[1].nodes.combat, '1'), null);
        assert.match(findNodeBeat(scenes[1].nodes.staging, '1').body, /场记分析/);
        assert.match(beatOptionLabel(scenes[1], '1'), /开场画面/);
    });

    it('shows an unsplit draft as one block', () => {
        const scenes = buildBeatViewerScenes({
            EP01_SC03: { drama: '【场景名称】走廊\n还没有切拍。' },
        });
        assert.deepEqual(scenes[0].beatIds, [WHOLE_NODE_BEAT_ID]);
        assert.match(findNodeBeat(scenes[0].nodes.drama, WHOLE_NODE_BEAT_ID).body, /还没有切拍/);
    });

    it('shows physical layout and camera staging as separate nodes', () => {
        assert.deepEqual(BEAT_VIEWER_NODES.map((node) => node.zh), [
            '文戏增强',
            '武戏增强',
            '物理编排',
            '拍摄编排',
            '建置与入戏',
        ]);
        const scenes = buildBeatViewerScenes({
            EP01_SC01: {
                layout: '[BEAT_START:1]\n【全场调度】\n锚=门\n[BEAT_END:1]',
                framing: '[BEAT_START:1]\n【拍摄借鉴】\n串场=某片\n[BEAT_END:1]',
            },
        });
        assert.match(findNodeBeat(scenes[0].nodes.layout, '1').body, /全场调度/);
        assert.doesNotMatch(findNodeBeat(scenes[0].nodes.layout, '1').body, /拍摄借鉴/);
        assert.match(findNodeBeat(scenes[0].nodes.framing, '1').body, /拍摄借鉴/);
        assert.doesNotMatch(findNodeBeat(scenes[0].nodes.framing, '1').body, /全场调度/);
    });

    it('shows the world placement map on the physical-layout beat', () => {
        const inside = [
            '[BEAT_START:1]',
            '甲坐在椅上。',
            '【角色道具世界分布图】',
            '物理建置变=变',
            'CHAR:[@甲]｜方式=相对｜锚=八仙桌北椅｜X=轴上｜Y=轴上｜Z=椅面',
            '[BEAT_END:1]',
        ].join('\n');
        const parts = splitLayoutBeat(parseNodeBeats(inside)[0].body);
        assert.match(parts.prose, /甲坐在椅上/);
        assert.match(parts.map, /【角色道具世界分布图】/);
        assert.match(parts.map, /方式=相对/);
        assert.doesNotMatch(parts.prose, /方式=相对/);

        const outside = [
            '【全场调度】',
            '开场=CHAR:[@甲]',
            '[BEAT_START:1]',
            '甲坐在椅上。',
            '[BEAT_END:1]',
            '【角色道具世界分布图】',
            '物理建置变=不变',
            'CHAR:[@甲]｜方式=相对｜锚=椅｜X=轴上｜Y=轴上｜Z=椅面',
            '[BEAT_STREAM_END]',
        ].join('\n');
        const beat = withLayoutPlacementMaps(outside, parseNodeBeats(outside))[0];
        assert.match(beat.body, /甲坐在椅上/);
        assert.match(beat.body, /【角色道具世界分布图】/);
        assert.match(beat.body, /物理建置变=不变/);
        assert.doesNotMatch(beat.body, /BEAT_STREAM_END/);
        assert.doesNotMatch(beat.body, /全场调度/);
    });

    it('fills a missing layout draft from the world-layout pipeline block', () => {
        const merged = mergePipelineSceneBlocks(
            {},
            [{
                node_name: 'scene_subskill_scene',
                scene_id: 'EP01_SC01',
                runtime_meta: {
                    current_step: 'world_layout',
                    scene_block: '[BEAT_START:1]\n【全场调度】\n[BEAT_END:1]',
                },
            }],
        );
        assert.match(merged.EP01_SC01.layout, /全场调度/);
        const scenes = buildBeatViewerScenes(merged);
        assert.match(findNodeBeat(scenes[0].nodes.layout, '1').body, /全场调度/);
    });

    it('fills a missing step from the pipeline block without replacing a stored draft', () => {
        const merged = mergePipelineSceneBlocks(
            { EP01_SC01: { drama: '已有文戏' } },
            [{
                node_name: 'scene_subskill_scene',
                scene_id: 'EP01_SC01',
                runtime_meta: {
                    current_step: 'staging',
                    scene_block: '[BEAT_START:1]\n建置正文\n[BEAT_END:1]',
                },
            }, {
                node_name: 'scene_subskill_scene',
                scene_id: 'EP01_SC04',
                runtime_meta: {
                    called_subskills: ['drama'],
                    scene_block: '- Beat 1：\n管道里的文戏',
                },
            }],
        );
        assert.equal(merged.EP01_SC01.drama, '已有文戏');
        assert.match(merged.EP01_SC01.staging, /建置正文/);
        assert.match(merged.EP01_SC04.drama, /管道里的文戏/);
        const scenes = buildBeatViewerScenes(merged);
        assert.equal(scenes.some((scene) => scene.sceneId === 'EP01_SC04'), true);
    });
});

describe('storyboard beat trace', () => {
    it('reads merged beats from shot logic', () => {
        assert.deepEqual(parseMergedBeatIds('Beat-Shot映射:合镜Beat=Beat1+Beat2｜Duration=11'), ['1', '2']);
        assert.deepEqual(parseMergedBeatIds('合镜Beat=Beat 4｜Duration=5<br>节奏:中'), ['4']);
        assert.deepEqual(parseMergedBeatIds('单Beat=B3｜Duration=2'), ['3']);
        assert.deepEqual(parseMergedBeatIds('合镜=Beat1+Beat2｜Duration=11'), ['1', '2']);
        assert.deepEqual(parseMergedBeatIds('节奏:中｜运镜:MS'), []);
    });

    it('selects the shots that cover a beat and keeps shot order', () => {
        const shots = normalizeStoryboardShots([
            { id: 9, shot_id: 'EP01_SC01_SH02', shot_logic_cn: '合镜Beat=Beat2+Beat3｜Duration=8', video_content: '第二镜' },
            { id: 3, shot_id: 'EP01_SC01_SH01', shot_logic_cn: '合镜Beat=Beat1｜Duration=5', video_content: '第一镜' },
        ]);
        assert.deepEqual(shots.map((shot) => shot.shotId), ['EP01_SC01_SH01', 'EP01_SC01_SH02']);
        assert.deepEqual(shotsCoveringBeat(shots, '2').map((shot) => shot.shotId), ['EP01_SC01_SH02']);
        assert.deepEqual(shotsCoveringBeat(shots, '1').map((shot) => shot.shotId), ['EP01_SC01_SH01']);
        assert.equal(shots[0].video, '第一镜');
    });

    it('reads the Chinese video prompt stored beside shot logic', () => {
        const shots = normalizeStoryboardShots([
            {
                id: 3,
                shot_id: 'EP01_SC01_SH01',
                shot_logic_cn: '合镜=Beat1+Beat2｜Duration=11',
                video_content: '',
                technical_notes: JSON.stringify({
                    video_prompt_cn: '(P1 0s–4s) 镜头在扁平青灰巨石上空。<br>福建松溪的山川在破晓中舒展。',
                }),
            },
        ]);
        assert.equal(shots[0].video, '(P1 0s–4s) 镜头在扁平青灰巨石上空。\n福建松溪的山川在破晓中舒展。');
        assert.deepEqual(shots[0].beatIds, ['1', '2']);
    });

    it('keeps a shot white-model clip with that storyboard', () => {
        const shots = normalizeStoryboardShots([
            {
                id: 3,
                shot_id: 'EP01_SC01_SH01',
                shot_logic_cn: '合镜Beat=Beat1｜Duration=4',
                technical_notes: JSON.stringify({
                    white_model_sheets: [
                        { name: '0度客栈大堂', video_url: '/uploads/a.mp4', image_url: '/uploads/a.mp4' },
                    ],
                }),
            },
        ]);
        assert.equal(shots[0].whiteModels.length, 1);
        assert.equal(shots[0].whiteModels[0].name, '0度客栈大堂');
        assert.equal(shots[0].whiteModels[0].video, true);
        assert.equal(shots[0].whiteModels[0].kind, 'animation');
        assert.equal(shots[0].whiteModels[0].url, '/uploads/a.mp4');
    });

    it('keeps a shot white-model still as an image of the opening pose', () => {
        const shots = normalizeStoryboardShots([
            {
                id: 3,
                shot_id: 'EP01_SC01_SH01',
                shot_logic_cn: '合镜Beat=Beat1｜Duration=4',
                technical_notes: JSON.stringify({
                    white_model_sheets: [
                        { name: '0度客栈大堂', kind: 'still', image_url: '/uploads/b.png' },
                        { name: '0度客栈大堂', kind: 'animation', video_url: '/uploads/a.mp4', image_url: '/uploads/a.mp4' },
                    ],
                }),
            },
        ]);
        assert.equal(shots[0].whiteModels.length, 2);
        assert.equal(shots[0].whiteModels[0].kind, 'still');
        assert.equal(shots[0].whiteModels[0].video, false);
        assert.equal(shots[0].whiteModels[0].url, '/uploads/b.png');
        assert.equal(shots[0].whiteModels[1].video, true);
    });

    it('shows an unsplit node draft against a beat selected from another node', () => {
        const scenes = buildBeatViewerScenes({
            EP01_SC01: {
                drama: '整段文戏，没有拍标记。',
                staging: '[BEAT_START:1]\n────【建置】────\n建置正文\n[BEAT_END:1]',
            },
        });
        assert.equal(findNodeBeat(scenes[0].nodes.drama, '1')?.body, '整段文戏，没有拍标记。');
        assert.match(findNodeBeat(scenes[0].nodes.staging, '1')?.body, /建置正文/);
    });

    it('keeps earlier node drafts when the live map only has staging', () => {
        const merged = mergeSubskillResultMaps(
            JSON.stringify({
                EP01_SC01: { drama: '文戏', combat: '武戏', framing: '编排', staging: '旧建置' },
            }),
            JSON.stringify({ EP01_SC01: { staging: '新建置' } }),
        );
        assert.equal(merged.EP01_SC01.drama, '文戏');
        assert.equal(merged.EP01_SC01.combat, '武戏');
        assert.equal(merged.EP01_SC01.framing, '编排');
        assert.equal(merged.EP01_SC01.staging, '新建置');
        const chained = mergeSubskillResultMaps(merged, JSON.stringify({
            EP01_SC01: { staging: '再建置' },
        }));
        assert.equal(chained.EP01_SC01.drama, '文戏');
        assert.equal(chained.EP01_SC01.staging, '再建置');
    });

    it('uses the canonical scene staging when an alias still has the previous draft', () => {
        const scenes = buildBeatViewerScenes({
            1: {
                drama: '[BEAT_START:1]\n- Beat 1：\n文戏正文\n[BEAT_END:1]',
                staging: '[BEAT_START:1]\n────【建置】────\n旧建置\n[BEAT_END:1]',
            },
            EP01_SC01: {
                staging: '[BEAT_START:1]\n────【建置】────\n新建置\n[BEAT_END:1]',
            },
        });
        assert.equal(scenes.length, 1);
        assert.equal(scenes[0].sceneId, 'EP01_SC01');
        assert.match(scenes[0].nodes.drama.text, /文戏正文/);
        assert.match(scenes[0].nodes.staging.text, /新建置/);
        assert.doesNotMatch(scenes[0].nodes.staging.text, /旧建置/);
        const reversed = buildBeatViewerScenes({
            EP01_SC01: {
                staging: '[BEAT_START:1]\n────【建置】────\n新建置\n[BEAT_END:1]',
            },
            1: {
                staging: '[BEAT_START:1]\n────【建置】────\n旧建置\n[BEAT_END:1]',
            },
        });
        assert.match(reversed[0].nodes.staging.text, /新建置/);
        assert.doesNotMatch(reversed[0].nodes.staging.text, /旧建置/);
    });

    it('joins drama stored under a scene-number alias with staging on the canonical id', () => {
        const scenes = buildBeatViewerScenes({
            1: { drama: '[BEAT_START:1]\n- Beat 1：\n文戏正文\n[BEAT_END:1]' },
            EP01_SC01: { staging: '[BEAT_START:1]\n────【建置】────\n建置正文\n[BEAT_END:1]' },
        });
        assert.equal(scenes.length, 1);
        assert.equal(scenes[0].sceneId, 'EP01_SC01');
        assert.match(scenes[0].nodes.drama.text, /文戏正文/);
        assert.match(scenes[0].nodes.staging.text, /建置正文/);
    });

    it('drops cleared node text from every alias until the rerun writes it back', () => {
        const cleared = omitClearedSceneSteps({
            1: { drama: '文戏', staging: '旧建置' },
            EP01_SC01: { drama: '文戏', staging: '旧建置' },
            EP01_SC01A: { staging: '另一场' },
        }, { sceneId: 'EP01_SC01', keys: ['staging'] });
        assert.equal(cleared.EP01_SC01.drama, '文戏');
        assert.equal(cleared.EP01_SC01.staging, undefined);
        assert.equal(cleared['1'].staging, undefined);
        assert.equal(cleared.EP01_SC01A.staging, '另一场');
        const scenes = buildBeatViewerScenes(cleared);
        const scene = scenes.find((item) => item.sceneId === 'EP01_SC01');
        assert.equal(scene.nodes.staging.text, '');
        assert.match(scene.nodes.drama.text, /文戏/);
    });

    it('shows the white model of the environment named in this scene', () => {
        const scene = {
            nodes: {
                framing: {
                    text: `【白模测算】
环境=客栈大堂｜原点=八仙桌
具=八仙桌｜东=0｜北=0
人=CHAR:[@甲]｜拍=开场｜东=0
【/白模测算】
【白模测算】
环境=后院｜原点=地面
【/白模测算】`,
                },
            },
        };
        const entities = [
            { name: '0度客栈大堂', type: 'environment', custom_attributes: { layout_image_url: 'https://cdn.example/angle.png' } },
            { name: '客栈大堂', type: 'environment', custom_attributes: { layout_image_url: 'https://cdn.example/hall.png' } },
            { name: '后院', type: 'ENV', custom_attributes: JSON.stringify({ layout_image_url: '/uploads/yard.png' }) },
            { name: '别处', type: 'environment', custom_attributes: { layout_image_url: 'https://cdn.example/other.png' } },
        ];
        const sheets = sceneWhiteModelSheets(scene, entities, { environment_name: '别处' });
        assert.deepEqual(sheets.map((item) => item.name), ['客栈大堂', '后院']);
        assert.equal(sheets[0].image_url, 'https://cdn.example/hall.png');
        const newer = sceneWhiteModelSheets(scene, [
            { id: 1, name: '客栈大堂', type: 'environment', custom_attributes: { layout_image_url: 'https://cdn.example/old-grid.png' } },
            { id: 2, name: '客栈大堂', type: 'environment', custom_attributes: { layout_image_url: 'https://cdn.example/panorama.png' } },
        ], null);
        assert.equal(newer[0].image_url, 'https://cdn.example/panorama.png');
        const fromBeat = sceneWhiteModelSheets({
            nodes: {
                layout: { text: '[BEAT_START:1]\n占用=客栈大堂\n人=CHAR:[@甲]｜东=0｜北=0\n[BEAT_END:1]' },
            },
        }, entities, null);
        assert.deepEqual(fromBeat.map((item) => item.name), ['客栈大堂']);
        const fromLayout = sceneWhiteModelSheets({
            nodes: {
                layout: {
                    text: `【白模测算】
环境=客栈大堂｜原点=八仙桌
【/白模测算】`,
                },
            },
        }, entities, null);
        assert.deepEqual(fromLayout.map((item) => item.name), ['客栈大堂']);
        const fallback = sceneWhiteModelSheets({ nodes: {} }, entities, { environment_name: '客栈大堂，别处' });
        assert.deepEqual(fallback.map((item) => item.image_url), [
            'https://cdn.example/hall.png',
            'https://cdn.example/other.png',
        ]);
    });

    it('matches a workspace scene by scene number', () => {
        const rows = [{ id: 12, scene_no: '3' }, { id: 13, scene_no: 'EP01_SC03A' }];
        assert.equal(matchWorkspaceScene(rows, 'EP01_SC03')?.id, 12);
        assert.equal(matchWorkspaceScene(rows, 'EP01_SC03A')?.id, 13);
    });
});
