import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronLeft, ChevronRight, Copy, Layers, X } from 'lucide-react';
import {
    BEAT_VIEWER_NODES,
    WHOLE_NODE_BEAT_ID,
    beatOptionLabel,
    buildBeatViewerScenes,
    findNodeBeat,
    matchWorkspaceScene,
    sceneWhiteModelSheets,
    mergePipelineSceneBlocks,
    omitClearedSceneSteps,
    mergeSubskillResultMaps,
    normalizeStoryboardShots,
    readSubskillResultsContent,
    shotOptionLabel,
    shotsCoveringBeat,
    splitLayoutBeat,
    splitStagingBeat,
} from '../beatViewer';
import { fetchBeatWhiteModel, generateBeatWhiteModel } from '../../../services/api';

const nodeTitle = (node, t) => t(node.zh, node.en);

const ReadBlock = ({ text }) => (
    <div className="whitespace-pre-wrap break-words text-[12px] leading-6 text-white/80">
        {text}
    </div>
);

const absoluteMediaUrl = (url) => {
    const text = String(url || '').trim();
    if (!text) return '';
    if (/^https?:/i.test(text) || text.startsWith('data:')) return text;
    return `${window.location.origin}${text.startsWith('/') ? text : `/${text}`}`;
};

const writeClipboard = async (text) => {
    try {
        if (navigator.clipboard?.writeText) {
            await navigator.clipboard.writeText(text);
            return;
        }
    } catch {
        // Fall through to the textarea path when the async clipboard is blocked.
    }
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.left = '-9999px';
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(area);
    if (!ok) throw new Error('copy failed');
};

const nodeCopyText = (entries) => {
    const found = (entries || []).filter((entry) => String(entry.beat?.body || '').trim());
    return found.map((entry) => {
        const body = String(entry.beat.body).trim();
        return found.length > 1 ? `Beat ${entry.id}\n${body}` : body;
    }).join('\n\n');
};

const storyboardCopyText = (shots, t) => (shots || [])
    .map((shot) => {
        const blocks = [];
        if (shot.logic) blocks.push(`${t('镜头逻辑', 'Shot logic')}\n${shot.logic}`);
        if (shot.video) blocks.push(`${t('中文视频提示词', 'Chinese video prompt')}\n${shot.video}`);
        if (!blocks.length) return '';
        return `${shot.shotId}\n${blocks.join('\n\n')}`;
    })
    .filter(Boolean)
    .join('\n\n');

const CopyContentButton = ({ text, t }) => {
    const [copied, setCopied] = useState(false);
    const timerRef = useRef(null);
    const value = String(text || '');
    useEffect(() => () => {
        if (timerRef.current) window.clearTimeout(timerRef.current);
    }, []);
    const onCopy = async () => {
        if (!value.trim()) return;
        try {
            await writeClipboard(value);
            setCopied(true);
            if (timerRef.current) window.clearTimeout(timerRef.current);
            timerRef.current = window.setTimeout(() => setCopied(false), 1600);
        } catch {
            setCopied(false);
        }
    };
    return (
        <button
            type="button"
            onClick={onCopy}
            disabled={!value.trim()}
            title={copied ? t('已复制', 'Copied') : t('复制', 'Copy')}
            aria-label={copied ? t('已复制', 'Copied') : t('复制节点内容', 'Copy node content')}
            className="inline-flex h-7 shrink-0 items-center gap-1 rounded-md border border-white/10 bg-white/5 px-2 text-[11px] font-semibold text-white/75 transition-colors hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-35"
        >
            {copied ? <Check className="h-3 w-3 text-emerald-300" /> : <Copy className="h-3 w-3" />}
            {copied ? t('已复制', 'Copied') : t('复制', 'Copy')}
        </button>
    );
};

const StagingBeatBody = ({ beat, t }) => {
    const parts = splitStagingBeat(beat?.body || '');
    const sections = [
        { key: 'setup', label: t('建置', 'Setup'), text: parts.setup },
        { key: 'play', label: t('入戏', 'Action'), text: parts.play },
        { key: 'notes', label: t('场记分析', 'Continuity notes'), text: parts.notes },
    ].filter((section) => section.text);
    if (!sections.length) return <ReadBlock text={beat?.body || ''} />;
    return (
        <div className="flex flex-col gap-3">
            {sections.map((section) => (
                <div key={section.key} className="rounded-lg border border-white/10 bg-white/[0.03]">
                    <div className="border-b border-white/10 px-3 py-1.5 text-[11px] font-semibold tracking-wide text-sky-200/90">
                        {section.label}
                    </div>
                    <div className="px-3 py-2">
                        <ReadBlock text={section.text} />
                    </div>
                </div>
            ))}
        </div>
    );
};

const LayoutBeatBody = ({ beat, t }) => {
    const parts = splitLayoutBeat(beat?.body || '');
    if (!parts.map) return <ReadBlock text={beat?.body || ''} />;
    const sections = [
        { key: 'prose', label: t('拍文', 'Beat text'), text: parts.prose },
        { key: 'map', label: '【角色道具世界分布图】', text: parts.map },
    ].filter((section) => section.text);
    return (
        <div className="flex flex-col gap-3">
            {sections.map((section) => (
                <div key={section.key} className="rounded-lg border border-white/10 bg-white/[0.03]">
                    <div className="border-b border-white/10 px-3 py-1.5 text-[11px] font-semibold tracking-wide text-sky-200/90">
                        {section.label}
                    </div>
                    <div className="px-3 py-2">
                        <ReadBlock text={section.text} />
                    </div>
                </div>
            ))}
        </div>
    );
};

const BeatBody = ({ node, beat, t }) => (
    node.key === 'staging'
        ? <StagingBeatBody beat={beat} t={t} />
        : node.key === 'layout'
            ? <LayoutBeatBody beat={beat} t={t} />
            : <ReadBlock text={beat.body} />
);

const NodeColumn = ({ node, entries, sceneHasText, shotWithoutBeat, t }) => {
    const title = nodeTitle(node, t);
    const found = (entries || []).filter((entry) => entry.beat?.body);
    const chars = found.reduce((sum, entry) => sum + entry.beat.body.length, 0);
    let body = null;
    if (shotWithoutBeat) {
        body = (
            <div className="text-xs leading-6 text-white/35">
                {t('这镜的镜头逻辑里没有合镜Beat，对不上这一节点。', 'This shot has no merged-beat marker, so it cannot be traced to this node.')}
            </div>
        );
    } else if (found.length) {
        body = (
            <div className="flex flex-col gap-3">
                {entries.map((entry) => (
                    <div key={entry.id}>
                        {entries.length > 1 ? (
                            <div className="mb-1 text-[11px] font-semibold text-sky-200/80">{`Beat ${entry.id}`}</div>
                        ) : null}
                        {entry.beat?.body ? (
                            <BeatBody node={node} beat={entry.beat} t={t} />
                        ) : (
                            <div className="text-xs leading-6 text-white/35">
                                {sceneHasText
                                    ? t('这一节点没有这一拍。', 'This node has no draft for this beat.')
                                    : (node.key === 'combat'
                                        ? t('本场没有武戏增强成稿。', 'This scene has no action-enhancement draft.')
                                        : t('本场没有这一节点的成稿。', 'This scene has no draft for this node.'))}
                            </div>
                        )}
                    </div>
                ))}
            </div>
        );
    } else if (!sceneHasText) {
        body = (
            <div className="text-xs leading-6 text-white/35">
                {node.key === 'combat'
                    ? t('本场没有武戏增强成稿。', 'This scene has no action-enhancement draft.')
                    : t('本场没有这一节点的成稿。', 'This scene has no draft for this node.')}
            </div>
        );
    } else {
        body = (
            <div className="text-xs leading-6 text-white/35">
                {t('这一节点没有这一拍。', 'This node has no draft for this beat.')}
            </div>
        );
    }
    return (
        <section className="flex h-[46vh] min-w-[220px] flex-1 flex-col overflow-hidden rounded-xl border border-white/10 bg-black/30 xl:h-full">
            <header className="flex items-center justify-between gap-2 border-b border-white/10 px-3 py-2">
                <div className="min-w-0">
                    <div className="truncate text-sm font-bold text-white">{title}</div>
                    {node.key === 'staging' ? (
                        <div className="text-[10px] text-white/40">{t('含场记分析', 'Includes continuity notes')}</div>
                    ) : null}
                </div>
                <div className="flex shrink-0 items-center gap-2">
                    {chars ? (
                        <span className="text-[10px] text-white/35">
                            {t(`${chars} 字`, `${chars} chars`)}
                        </span>
                    ) : null}
                    <CopyContentButton text={nodeCopyText(entries)} t={t} />
                </div>
            </header>
            <div className="min-h-0 flex-1 overflow-y-auto px-3 py-3 custom-scrollbar">
                {body}
            </div>
        </section>
    );
};

const StoryboardColumn = ({ shots, status, t }) => {
    let body = null;
    if (status === 'loading') {
        body = <div className="text-xs leading-6 text-white/35">{t('正在读取分镜…', 'Loading storyboards…')}</div>;
    } else if (!shots.length) {
        body = (
            <div className="text-xs leading-6 text-white/35">
                {status === 'unmatched'
                    ? t('没有分镜盖住这一拍。', 'No storyboard covers this beat.')
                    : status === 'missing'
                    ? t('工作区里还没有这场，分镜对不上。', 'This scene is not in the workspace, so there is no storyboard to trace.')
                    : status === 'error'
                        ? t('分镜没有读出来。', 'Storyboards could not be loaded.')
                        : t('本场还没有分镜。', 'This scene has no storyboard yet.')}
            </div>
        );
    } else {
        body = (
            <div className="flex flex-col gap-3">
                {shots.map((shot) => (
                    <div key={shot.key} className="rounded-lg border border-white/10 bg-white/[0.03]">
                        <div className="border-b border-white/10 px-3 py-1.5 text-[11px] font-semibold text-sky-200/90">
                            {shot.shotId}
                            {shot.beatIds.length
                                ? t(` · 覆盖 Beat ${shot.beatIds.join('、')}`, ` · covers Beat ${shot.beatIds.join(', ')}`)
                                : t(' · 未标拍', ' · no beat marker')}
                        </div>
                        <div className="flex flex-col gap-2 px-3 py-2">
                            {shot.logic ? (
                                <div>
                                    <div className="mb-1 text-[10px] font-semibold tracking-wide text-white/40">{t('镜头逻辑', 'Shot logic')}</div>
                                    <ReadBlock text={shot.logic} />
                                </div>
                            ) : null}
                            {shot.video ? (
                                <div>
                                    <div className="mb-1 text-[10px] font-semibold tracking-wide text-white/40">{t('中文视频提示词', 'Chinese video prompt')}</div>
                                    <ReadBlock text={shot.video} />
                                </div>
                            ) : null}
                        </div>
                    </div>
                ))}
            </div>
        );
    }
    return (
        <section className="flex h-[46vh] min-w-[240px] flex-1 flex-col overflow-hidden rounded-xl border border-sky-400/20 bg-black/30 xl:h-full">
            <header className="flex items-center justify-between gap-2 border-b border-white/10 px-3 py-2">
                <div className="min-w-0">
                    <div className="truncate text-sm font-bold text-white">{t('分镜生成', 'Storyboard')}</div>
                    <div className="text-[10px] text-white/40">{t('按合镜Beat回看上一拍', 'Trace back through 合镜Beat')}</div>
                </div>
                <CopyContentButton text={storyboardCopyText(shots, t)} t={t} />
            </header>
            <div className="min-h-0 flex-1 overflow-y-auto px-3 py-3 custom-scrollbar">
                {body}
            </div>
        </section>
    );
};

export default function BeatViewerModal({
    open,
    onClose,
    uiLang = 'zh',
    resultsRaw = '',
    persistedResultsRaw = '',
    episodeId = '',
    fetchEpisode = null,
    pipelineNodes = [],
    workspaceScenes = [],
    entities = [],
    fetchShots = null,
    onRefreshEntities = null,
    clearedSceneSteps = null,
}) {
    const t = React.useCallback((zh, en) => (uiLang === 'zh' ? zh : en), [uiLang]);
    const [fetchedResultsRaw, setFetchedResultsRaw] = useState('');
    const pipelineSignature = (Array.isArray(pipelineNodes) ? pipelineNodes : []).map((node) => (
        [
            node?.node_name,
            node?.scene_id,
            node?.status,
            node?.runtime_meta?.current_step,
            String(node?.runtime_meta?.scene_block || '').slice(-32),
        ].join(':')
    )).join('|');
    const scenes = useMemo(() => {
        const stored = mergeSubskillResultMaps(
            mergeSubskillResultMaps(persistedResultsRaw, resultsRaw),
            fetchedResultsRaw,
        );
        return buildBeatViewerScenes(omitClearedSceneSteps(
            mergePipelineSceneBlocks(stored, pipelineNodes),
            clearedSceneSteps,
        ));
    }, [clearedSceneSteps, fetchedResultsRaw, persistedResultsRaw, pipelineNodes, resultsRaw]);
    const [sceneId, setSceneId] = useState('');
    const [beatId, setBeatId] = useState('');
    const [shotKey, setShotKey] = useState('');
    const [traceFromShot, setTraceFromShot] = useState(false);
    const [shots, setShots] = useState([]);
    const [shotsStatus, setShotsStatus] = useState('idle');
    const [whiteModelOpen, setWhiteModelOpen] = useState(false);
    const [whiteModelBeatOnly, setWhiteModelBeatOnly] = useState(false);
    const [beatModel, setBeatModel] = useState(null);
    const [beatModelBusy, setBeatModelBusy] = useState('');
    const [beatModelError, setBeatModelError] = useState('');

    useEffect(() => {
        if (!open || typeof onRefreshEntities !== 'function') return undefined;
        onRefreshEntities();
        return undefined;
    }, [onRefreshEntities, open]);

    useEffect(() => {
        if (!open || !episodeId || typeof fetchEpisode !== 'function') return undefined;
        let cancelled = false;
        fetchEpisode(episodeId).then((episode) => {
            if (cancelled) return;
            setFetchedResultsRaw(readSubskillResultsContent(episode?.ai_stage_outputs || ''));
        }).catch(() => {});
        return () => { cancelled = true; };
    }, [episodeId, fetchEpisode, open, pipelineSignature]);

    useEffect(() => {
        if (!open) return undefined;
        const onKey = (event) => {
            if (event.key !== 'Escape') return;
            if (whiteModelOpen) {
                setWhiteModelOpen(false);
                return;
            }
            onClose?.();
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [onClose, open, whiteModelOpen]);

    useEffect(() => {
        if (!open) return;
        setSceneId((prev) => (scenes.some((scene) => scene.sceneId === prev) ? prev : (scenes[0]?.sceneId || '')));
    }, [open, scenes]);

    const scene = scenes.find((item) => item.sceneId === sceneId) || null;
    const workspaceScene = useMemo(
        () => matchWorkspaceScene(workspaceScenes, sceneId),
        [sceneId, workspaceScenes],
    );
    const dbSceneId = Number(workspaceScene?.id || 0);
    const whiteModelSheets = useMemo(
        () => sceneWhiteModelSheets(scene, entities, workspaceScene),
        [entities, scene, workspaceScene],
    );
    useEffect(() => {
        setWhiteModelOpen(false);
    }, [sceneId]);

    useEffect(() => {
        if (!open || !episodeId || !sceneId || !beatId || beatId === WHOLE_NODE_BEAT_ID) {
            setBeatModel(null);
            return undefined;
        }
        let cancelled = false;
        fetchBeatWhiteModel(episodeId, sceneId, beatId)
            .then((row) => {
                if (!cancelled) setBeatModel(row && typeof row === 'object' ? row : null);
            })
            .catch(() => {
                if (!cancelled) setBeatModel(null);
            });
        return () => { cancelled = true; };
    }, [beatId, episodeId, open, sceneId, whiteModelOpen]);

    useEffect(() => {
        if (!scene) {
            setBeatId('');
            return;
        }
        setBeatId((prev) => (scene.beatIds.includes(prev) ? prev : (scene.beatIds[0] || '')));
    }, [scene]);

    useEffect(() => {
        setShotKey('');
        setTraceFromShot(false);
    }, [sceneId]);

    useEffect(() => {
        if (!open || !sceneId) {
            setShots([]);
            setShotsStatus('idle');
            return undefined;
        }
        if (!dbSceneId || typeof fetchShots !== 'function') {
            setShots([]);
            setShotsStatus('missing');
            return undefined;
        }
        let cancelled = false;
        setShotsStatus('loading');
        fetchShots(dbSceneId)
            .then((rows) => {
                if (cancelled) return;
                setShots(normalizeStoryboardShots(rows));
                setShotsStatus('ready');
            })
            .catch(() => {
                if (cancelled) return;
                setShots([]);
                setShotsStatus('error');
            });
        return () => { cancelled = true; };
    }, [dbSceneId, fetchShots, open, sceneId]);

    if (!open) return null;

    const activeShot = shots.find((shot) => shot.key === shotKey) || null;
    const tracedBeatIds = (traceFromShot && activeShot)
        ? activeShot.beatIds
        : (beatId ? [beatId] : []);
    const displayShots = (traceFromShot && activeShot)
        ? [activeShot]
        : (beatId === WHOLE_NODE_BEAT_ID ? shots : shotsCoveringBeat(shots, beatId));
    const beatIndex = scene ? scene.beatIds.indexOf(beatId) : -1;
    const shotIndex = activeShot ? shots.findIndex((shot) => shot.key === activeShot.key) : -1;
    const chooseBeat = (nextId) => {
        setBeatId(nextId);
        setTraceFromShot(false);
        setShotKey('');
    };
    const chooseShot = (nextKey) => {
        if (!nextKey) {
            setShotKey('');
            setTraceFromShot(false);
            return;
        }
        const shot = shots.find((item) => item.key === nextKey);
        setShotKey(nextKey);
        setTraceFromShot(true);
        const first = shot?.beatIds?.[0];
        if (first && scene?.beatIds?.includes(first)) setBeatId(first);
    };
    const goBeat = (delta) => {
        if (!scene || beatIndex < 0) return;
        const next = scene.beatIds[beatIndex + delta];
        if (next) chooseBeat(next);
    };
    const goShot = (delta) => {
        if (!shots.length) return;
        if (shotIndex < 0) {
            if (delta > 0) chooseShot(shots[0].key);
            return;
        }
        const next = shots[shotIndex + delta];
        if (next) chooseShot(next.key);
    };
    const beatReady = Boolean(episodeId && sceneId && beatId && beatId !== WHOLE_NODE_BEAT_ID);
    const generateBeatModel = async (kind) => {
        if (!beatReady || beatModelBusy) return;
        setBeatModelBusy(kind);
        setBeatModelError('');
        try {
            const row = await generateBeatWhiteModel(episodeId, sceneId, beatId, kind);
            setBeatModel(row && typeof row === 'object' ? row : null);
            setWhiteModelBeatOnly(true);
            setWhiteModelOpen(true);
        } catch (error) {
            const detail = error?.response?.data?.detail || error?.message || String(error);
            setBeatModelError(typeof detail === 'string' ? detail : JSON.stringify(detail));
        } finally {
            setBeatModelBusy('');
        }
    };
    const beatPhysicalUrl = String(beatModel?.physical_url || '').trim();
    const beatClayUrl = String(beatModel?.clay_url || '').trim();
    const beatMotionUrl = String(beatModel?.motion_url || '').trim();
    const beatPhysicalAt = String(beatModel?.physical_at || '').trim();
    const beatClayAt = String(beatModel?.clay_at || '').trim();
    const beatMotionAt = String(beatModel?.motion_at || '').trim();
    const whiteModelAt = beatClayAt || beatPhysicalAt;
    const shotWhiteModels = displayShots.flatMap((shot) => (
        (Array.isArray(shot.whiteModels) ? shot.whiteModels : []).map((sheet) => ({
            ...sheet,
            shotId: shot.shotId,
        }))
    ));
    const canViewWhiteModel = whiteModelSheets.length > 0 || shotWhiteModels.length > 0;
    const traceHint = (traceFromShot && activeShot)
        ? (activeShot.beatIds.length
            ? t(
                `${activeShot.shotId} 往前对应 Beat ${activeShot.beatIds.join('、')}`,
                `${activeShot.shotId} traces back to Beat ${activeShot.beatIds.join(', ')}`,
            )
            : t(
                `${activeShot.shotId} 的镜头逻辑里没有合镜Beat。`,
                `${activeShot.shotId} has no merged-beat marker in its shot logic.`,
            ))
        : (displayShots.length
            ? t(
                `Beat ${beatId} 落在 ${displayShots.map((shot) => shot.shotId).join('、')}`,
                `Beat ${beatId} lands in ${displayShots.map((shot) => shot.shotId).join(', ')}`,
            )
            : '');

    return (
        <div
            className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-3 backdrop-blur-sm sm:p-6"
            onClick={() => onClose?.()}
        >
            <div
                className="flex h-[min(92vh,960px)] w-full max-w-[1680px] flex-col overflow-hidden rounded-2xl border border-white/10 bg-[#141414] shadow-2xl"
                onClick={(event) => event.stopPropagation()}
            >
                <div className="flex items-start justify-between gap-3 border-b border-white/10 px-4 py-3 sm:px-5">
                    <div className="min-w-0">
                        <h3 className="flex items-center gap-2 text-lg font-bold text-white">
                            <Layers className="h-5 w-5 shrink-0 text-sky-300" />
                            {t('节拍查看器', 'Beat viewer')}
                        </h3>
                        <p className="mt-1 text-xs text-white/45">
                            {t(
                                '选节拍看五个上游节点和盖住它的分镜。选一镜时，按合镜Beat往前展开文戏、武戏、物理编排、拍摄编排和建置与入戏。',
                                'Pick a beat to see the five upstream nodes and the shots that cover it. Pick a shot to trace 合镜Beat back through drama, action, world layout, camera staging, and blocking.',
                            )}
                        </p>
                    </div>
                    <button
                        type="button"
                        onClick={() => onClose?.()}
                        className="shrink-0 rounded-lg bg-white/10 px-3 py-1.5 text-sm font-bold text-white transition-colors hover:bg-white/20"
                        aria-label={t('关闭', 'Close')}
                    >
                        <X className="h-4 w-4" />
                    </button>
                </div>

                <div className="flex flex-wrap items-center gap-2 border-b border-white/10 px-4 py-3 sm:px-5">
                    <label className="flex min-w-[220px] flex-1 flex-col gap-1 text-[10px] font-semibold tracking-wide text-white/45">
                        {t('场景', 'Scene')}
                        <select
                            value={sceneId}
                            onChange={(event) => setSceneId(event.target.value)}
                            disabled={!scenes.length}
                            className="h-9 rounded-lg border border-white/10 bg-black/40 px-2 text-sm font-medium text-white outline-none focus:border-sky-400/50"
                        >
                            {!scenes.length ? (
                                <option value="">{t('暂无逐场成稿', 'No per-scene drafts')}</option>
                            ) : scenes.map((item) => (
                                <option key={item.sceneId} value={item.sceneId}>
                                    {item.name
                                        ? `${item.sceneId} · ${item.name} · ${item.beatIds.length}${t('拍', ' beats')}`
                                        : `${item.sceneId} · ${item.beatIds.length}${t('拍', ' beats')}`}
                                </option>
                            ))}
                        </select>
                    </label>
                    <div className="pt-4">
                        <button
                            type="button"
                            onClick={async () => {
                                if (typeof onRefreshEntities === 'function') {
                                    try {
                                        await onRefreshEntities();
                                    } catch {
                                        // Keep the picture already on this scene if the refresh fails.
                                    }
                                }
                                if (dbSceneId && typeof fetchShots === 'function') {
                                    try {
                                        const rows = await fetchShots(dbSceneId);
                                        setShots(normalizeStoryboardShots(rows));
                                        setShotsStatus('ready');
                                    } catch {
                                        // Keep the clips already loaded for this scene.
                                    }
                                }
                                setWhiteModelBeatOnly(false);
                                setWhiteModelOpen(true);
                            }}
                            disabled={!canViewWhiteModel}
                            title={canViewWhiteModel
                                ? t('查看这一场的白模，以及当前分镜的白模动画', 'View this scene’s white model and the current shot’s clip')
                                : t('这一场和当前分镜都还没有白模', 'This scene and the current shot have no white model yet')}
                            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-sky-400/35 bg-sky-500/15 px-3 text-xs font-bold text-sky-100 transition-colors hover:bg-sky-500/25 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                            <Layers className="h-3.5 w-3.5" />
                            {(whiteModelSheets.length + shotWhiteModels.length) > 1
                                ? t(`查看白模（${whiteModelSheets.length + shotWhiteModels.length}）`, `White model (${whiteModelSheets.length + shotWhiteModels.length})`)
                                : t('查看白模', 'White model')}
                        </button>
                    </div>
                    <label className="flex min-w-[220px] flex-[1.4] flex-col gap-1 text-[10px] font-semibold tracking-wide text-white/45">
                        {t('节拍', 'Beat')}
                        <select
                            value={beatId}
                            onChange={(event) => chooseBeat(event.target.value)}
                            disabled={!scene?.beatIds?.length}
                            className="h-9 rounded-lg border border-white/10 bg-black/40 px-2 text-sm font-medium text-white outline-none focus:border-sky-400/50"
                        >
                            {(scene?.beatIds || []).map((id) => (
                                <option key={id} value={id}>
                                    {id === WHOLE_NODE_BEAT_ID
                                        ? t('整段（未切拍）', 'Whole draft (no beat split)')
                                        : beatOptionLabel(scene, id)}
                                </option>
                            ))}
                        </select>
                    </label>
                    <div className="flex items-center gap-1 pt-4">
                        <button
                            type="button"
                            onClick={() => goBeat(-1)}
                            disabled={beatIndex <= 0}
                            className="inline-flex h-9 items-center gap-1 rounded-lg border border-white/10 bg-white/5 px-2.5 text-xs font-bold text-white/80 transition-colors hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                            <ChevronLeft className="h-3.5 w-3.5" />
                            {t('上一拍', 'Previous')}
                        </button>
                        <button
                            type="button"
                            onClick={() => goBeat(1)}
                            disabled={!scene || beatIndex < 0 || beatIndex >= scene.beatIds.length - 1}
                            className="inline-flex h-9 items-center gap-1 rounded-lg border border-white/10 bg-white/5 px-2.5 text-xs font-bold text-white/80 transition-colors hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                            {t('下一拍', 'Next')}
                            <ChevronRight className="h-3.5 w-3.5" />
                        </button>
                        <button
                            type="button"
                            onClick={() => generateBeatModel('physical')}
                            disabled={!beatReady || Boolean(beatModelBusy)}
                            title={t('在资产环境的布局板上加这一拍的角色和道具', 'Add this beat’s characters and props on the environment layout board')}
                            className="inline-flex h-9 items-center rounded-lg border border-sky-400/35 bg-sky-500/15 px-2.5 text-xs font-bold text-sky-100 transition-colors hover:bg-sky-500/25 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                            {beatModelBusy === 'physical' ? t('生成中', 'Generating') : t('物理建置', 'Physical plate')}
                        </button>
                        <button
                            type="button"
                            onClick={() => generateBeatModel('clay')}
                            disabled={!beatReady || Boolean(beatModelBusy)}
                            title={t('按拍摄编排的机位，对这一拍的物理建置做拍摄', 'Shoot this beat’s physical plate with the locked camera')}
                            className="inline-flex h-9 items-center rounded-lg border border-sky-400/35 bg-sky-500/15 px-2.5 text-xs font-bold text-sky-100 transition-colors hover:bg-sky-500/25 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                            {beatModelBusy === 'clay' ? t('生成中', 'Generating') : t('节拍白膜', 'Beat clay')}
                        </button>
                        <button
                            type="button"
                            onClick={() => {
                                setWhiteModelBeatOnly(true);
                                setWhiteModelOpen(true);
                            }}
                            disabled={!beatPhysicalUrl && !beatClayUrl}
                            className="inline-flex h-9 items-center rounded-lg border border-white/10 bg-white/5 px-2.5 text-xs font-bold text-white/80 transition-colors hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                            {t('查看本拍', 'View beat')}
                        </button>
                    </div>
                    {beatModelError ? (
                        <div className="w-full text-[11px] leading-5 text-amber-200/90">{beatModelError}</div>
                    ) : null}
                    <label className="flex min-w-[240px] flex-[1.3] flex-col gap-1 text-[10px] font-semibold tracking-wide text-white/45">
                        {t('分镜', 'Shot')}
                        <select
                            value={traceFromShot ? shotKey : ''}
                            onChange={(event) => chooseShot(event.target.value)}
                            disabled={!shots.length}
                            className="h-9 rounded-lg border border-white/10 bg-black/40 px-2 text-sm font-medium text-white outline-none focus:border-sky-400/50"
                        >
                            <option value="">
                                {shots.length
                                    ? t('按当前节拍显示', 'Follow the current beat')
                                    : t('暂无分镜', 'No storyboard')}
                            </option>
                            {shots.map((shot) => (
                                <option key={shot.key} value={shot.key}>
                                    {shotOptionLabel(shot)}
                                </option>
                            ))}
                        </select>
                    </label>
                    <div className="flex items-center gap-1 pt-4">
                        <button
                            type="button"
                            onClick={() => goShot(-1)}
                            disabled={shotIndex <= 0}
                            className="inline-flex h-9 items-center gap-1 rounded-lg border border-white/10 bg-white/5 px-2.5 text-xs font-bold text-white/80 transition-colors hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                            <ChevronLeft className="h-3.5 w-3.5" />
                            {t('上一镜', 'Previous shot')}
                        </button>
                        <button
                            type="button"
                            onClick={() => goShot(1)}
                            disabled={!shots.length || (shotIndex >= 0 && shotIndex >= shots.length - 1)}
                            className="inline-flex h-9 items-center gap-1 rounded-lg border border-white/10 bg-white/5 px-2.5 text-xs font-bold text-white/80 transition-colors hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-40"
                        >
                            {t('下一镜', 'Next shot')}
                            <ChevronRight className="h-3.5 w-3.5" />
                        </button>
                    </div>
                </div>
                {traceHint ? (
                    <div className="border-b border-white/10 px-4 py-2 text-xs text-sky-100/80 sm:px-5">
                        {traceHint}
                    </div>
                ) : null}

                <div className="min-h-0 flex-1 overflow-y-auto p-3 sm:p-4">
                    {!scenes.length ? (
                        <div className="flex h-full items-center justify-center px-6 text-center text-sm leading-6 text-white/45">
                            {t(
                                '还没有可查看的逐场成稿。完成文戏增强、武戏增强、物理编排、拍摄编排、建置与入戏或分镜后，就可以按节拍对照。',
                                'No per-scene drafts yet. After drama, action, world layout, camera staging, blocking, or storyboards finish, beats can be compared here.',
                            )}
                        </div>
                    ) : (
                        <div className="flex h-full min-h-[46vh] gap-3 overflow-x-auto">
                            {BEAT_VIEWER_NODES.map((node) => (
                                <NodeColumn
                                    key={node.key}
                                    node={node}
                                    entries={tracedBeatIds.map((id) => ({
                                        id,
                                        beat: findNodeBeat(scene?.nodes?.[node.key], id),
                                    }))}
                                    sceneHasText={Boolean(scene?.nodes?.[node.key]?.text)}
                                    shotWithoutBeat={Boolean(traceFromShot && activeShot && !activeShot.beatIds.length)}
                                    t={t}
                                />
                            ))}
                            <StoryboardColumn
                                shots={displayShots}
                                status={shotsStatus === 'ready' && shots.length > 0 && displayShots.length === 0 ? 'unmatched' : shotsStatus}
                                t={t}
                            />
                        </div>
                    )}
                </div>
            </div>
            {whiteModelOpen ? (
                <div
                    className="fixed inset-0 z-[70] flex items-center justify-center bg-black/80 p-4"
                    onClick={(event) => {
                        event.stopPropagation();
                        setWhiteModelOpen(false);
                    }}
                >
                    <div
                        className="flex max-h-[88vh] w-full max-w-7xl flex-col overflow-hidden rounded-2xl border border-white/10 bg-[#161616] shadow-2xl"
                        onClick={(event) => event.stopPropagation()}
                    >
                        <div className="flex items-center justify-between gap-3 border-b border-white/10 px-4 py-3">
                            <div className="min-w-0">
                                <div className="flex min-w-0 items-baseline gap-2">
                                    <div className="truncate text-sm font-bold text-white">
                                        {t('白模', 'White model')}
                                        {scene?.name ? ` · ${scene.name}` : (scene?.sceneId ? ` · ${scene.sceneId}` : '')}
                                    </div>
                                    {whiteModelAt ? (
                                        <div className="shrink-0 text-sm font-bold text-white">{whiteModelAt}</div>
                                    ) : null}
                                </div>
                                <div className="text-[11px] text-white/40">
                                    {shotWhiteModels.length
                                        ? t('这一场的白模，以及当前分镜的白模动画', 'This scene’s white model, and the current shot’s clip')
                                        : t('这一场主环境的白模', 'White model for this scene’s main environment')}
                                </div>
                            </div>
                            <button
                                type="button"
                                onClick={() => setWhiteModelOpen(false)}
                                className="shrink-0 rounded-lg bg-white/10 px-3 py-1.5 text-sm font-bold text-white hover:bg-white/20"
                                aria-label={t('关闭白模', 'Close white model')}
                            >
                                <X className="h-4 w-4" />
                            </button>
                        </div>
                        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
                            {[
                                beatClayUrl ? {
                                    key: 'clay',
                                    url: beatClayUrl,
                                    script: String(beatModel?.clay_blender || ''),
                                    caption: t(
                                        `Beat ${beatId} · 节拍白膜${beatClayAt ? ` · ${beatClayAt}` : ''}`,
                                        `Beat ${beatId} · clay${beatClayAt ? ` · ${beatClayAt}` : ''}`,
                                    ),
                                } : null,
                                beatMotionUrl ? {
                                    key: 'motion',
                                    url: beatMotionUrl,
                                    video: true,
                                    script: String(beatModel?.motion_script || ''),
                                    caption: t(
                                        `Beat ${beatId} · 走位动画${beatMotionAt ? ` · ${beatMotionAt}` : ''}`,
                                        `Beat ${beatId} · walk${beatMotionAt ? ` · ${beatMotionAt}` : ''}`,
                                    ),
                                } : null,
                                beatPhysicalUrl ? {
                                    key: 'physical',
                                    url: beatPhysicalUrl,
                                    script: String(beatModel?.physical_blender || ''),
                                    caption: beatModel?.reused
                                        ? t(
                                            `Beat ${beatId} · 物理建置 · 沿用上一拍${beatPhysicalAt ? ` · ${beatPhysicalAt}` : ''}`,
                                            `Beat ${beatId} · physical plate · previous beat${beatPhysicalAt ? ` · ${beatPhysicalAt}` : ''}`,
                                        )
                                        : t(
                                            `Beat ${beatId} · 物理建置${beatPhysicalAt ? ` · ${beatPhysicalAt}` : ''}`,
                                            `Beat ${beatId} · physical plate${beatPhysicalAt ? ` · ${beatPhysicalAt}` : ''}`,
                                        ),
                                } : null,
                            ].filter(Boolean).map((sheet) => {
                                const full = absoluteMediaUrl(sheet.url);
                                return (
                                    <figure key={sheet.key} className="m-0">
                                        <figcaption className="mb-2 text-xs font-semibold text-white/70">{sheet.caption}</figcaption>
                                        <div className="grid items-start gap-3 lg:grid-cols-2">
                                            {sheet.video ? (
                                                <video
                                                    key={full}
                                                    src={full}
                                                    controls
                                                    playsInline
                                                    className="max-h-[70vh] w-full rounded-lg border border-white/10 bg-black"
                                                />
                                            ) : (
                                            <a href={full} target="_blank" rel="noreferrer" className="block min-w-0">
                                                <img
                                                    key={full}
                                                    src={full}
                                                    alt={sheet.caption}
                                                    className="max-h-[70vh] w-full rounded-lg border border-white/10 bg-white object-contain"
                                                />
                                            </a>
                                            )}
                                            <pre className="m-0 max-h-[70vh] min-w-0 overflow-auto whitespace-pre rounded-lg border border-white/10 bg-black/50 p-3 font-mono text-[11px] leading-5 text-white/75">
                                                {sheet.script || t('这一张还没有执行脚本。重新生成后，当次交给 Blender 的脚本会出现在这里。', 'This image has no executed script yet. Generate it again and the Blender script from that run appears here.')}
                                            </pre>
                                        </div>
                                    </figure>
                                );
                            })}
                            {(whiteModelBeatOnly ? [] : whiteModelSheets).map((sheet) => {
                                const url = String(sheet.image_url || '').trim();
                                const full = absoluteMediaUrl(url);
                                return (
                                    <figure key={`scene-${sheet.name}-${url}`} className="m-0">
                                        <figcaption className="mb-2 text-xs font-semibold text-white/70">
                                            {t('这一场', 'This scene')}
                                            {sheet.name ? ` · ${sheet.name}` : ''}
                                        </figcaption>
                                        <a href={full} target="_blank" rel="noreferrer" className="block">
                                            <img
                                                src={full}
                                                alt={sheet.name}
                                                className="max-h-[70vh] w-full rounded-lg border border-white/10 bg-white object-contain"
                                            />
                                        </a>
                                    </figure>
                                );
                            })}
                            {shotWhiteModels.map((sheet) => {
                                const full = absoluteMediaUrl(sheet.url);
                                const caption = `${sheet.shotId || t('分镜', 'Shot')} · ${sheet.kind === 'still' ? t('静图', 'Still') : t('动画', 'Clip')}${sheet.name ? ` · ${sheet.name}` : ''}`;
                                return (
                                    <figure key={`shot-${sheet.shotId}-${sheet.url}`} className="m-0">
                                        <figcaption className="mb-2 text-xs font-semibold text-white/70">{caption}</figcaption>
                                        {sheet.video ? (
                                            <video
                                                src={full}
                                                controls
                                                playsInline
                                                className="max-h-[70vh] w-full rounded-lg border border-white/10 bg-black"
                                            />
                                        ) : (
                                            <a href={full} target="_blank" rel="noreferrer" className="block">
                                                <img
                                                    src={full}
                                                    alt={caption}
                                                    className="max-h-[70vh] w-full rounded-lg border border-white/10 bg-white object-contain"
                                                />
                                            </a>
                                        )}
                                    </figure>
                                );
                            })}
                        </div>
                    </div>
                </div>
            ) : null}
        </div>
    );
}
