import React, { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
    Image, Video, Upload, Link as LinkIcon, Plus, X, 
    MoreVertical, Trash2, Edit2, Info, Maximize2,
    Folder, User, Film, Globe, Layers, ArrowDown, ArrowUp,
    Sparkles, Copy, Loader2, CheckCircle, Settings, Calendar, AlertTriangle, FolderOpen, Download
} from 'lucide-react';
import { fetchAssets, fetchProjects, fetchEpisodes, createAsset, uploadAsset, deleteAsset, deleteAssetsBatch, updateAsset, analyzeAssetImage, fetchUnreferencedAssetIds, probeAssetMetadata, backfillAssetsMetadata } from '../services/api';
import { useLog } from '../context/LogContext';
import { API_URL, BASE_URL, ASSET_BASE_URL } from '../config';
import RefineControl from './RefineControl.jsx';
import FunctionApiSelector from './FunctionApiSelector';
import { useFunctionApis } from './useFunctionApis';
import { confirmUiMessage } from '../lib/uiMessage';
import { getUiLang, tUI } from '../lib/uiLang';
import { SafeImage, getThumbUrl } from '../pages/editor/editorHelpers';
import AssetPreviewMetaBar, { formatGeneratedAt } from './AssetPreviewMetaBar';

// Helper to construct full URL if relative
const getFullUrl = (url) => {
    const raw = String(url || '').trim();
    if (!raw) return '';
    if (raw.startsWith('http') || raw.startsWith('blob:') || raw.startsWith('data:')) return raw;
    
    let normalizedPath = raw;
    if (!normalizedPath.includes('/') && /^[A-Za-z0-9_.-]+$/.test(normalizedPath)) {
        normalizedPath = `/uploads/${normalizedPath}`;
    }
    
    if (normalizedPath.startsWith('/')) {
        const resolvedAssetBase = String(ASSET_BASE_URL || BASE_URL || '').trim();
        const base = resolvedAssetBase.endsWith('/') ? resolvedAssetBase.slice(0, -1) : resolvedAssetBase;
        return `${base}${normalizedPath}`;
    }
    if (normalizedPath.startsWith('uploads/')) {
        const resolvedAssetBase = String(ASSET_BASE_URL || BASE_URL || '').trim();
        const base = resolvedAssetBase.endsWith('/') ? resolvedAssetBase.slice(0, -1) : resolvedAssetBase;
        return `${base}/${normalizedPath}`;
    }
    return normalizedPath;
};

// Helper to normalize asset types
const getAssetCategory = (type) => {
    if (!type) return 'unknown';
    const t = String(type).toLowerCase();
    if (t.includes('video')) return 'video';
    if (t.includes('image') || t.includes('frame') || t.includes('photo')) return 'image';
    return t; // fallback
};

const inferDownloadName = (asset, index = 0) => {
    const existing = String(asset?.filename || '').trim();
    if (existing) return existing;
    const category = getAssetCategory(asset?.type);
    const fallbackExt = category === 'video' ? 'mp4' : 'png';
    return `asset_${String(index + 1).padStart(3, '0')}.${fallbackExt}`;
};


const LOCAL_DIR_RESTORE_HINT_KEY = 'assets_local_dir_restore_hint_v1';
const GRID_MEDIA_PLACEHOLDER_SRC = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=';

const isKnownBrokenLegacyUrl = (url) => {
    const raw = String(url || '').trim();
    if (!raw) return false;
    return /^https?:\/\/file\d+\.aitohumanize\.com\/file\//i.test(raw);
};

const parseMetaForGrouping = (rawMeta) => {
    let meta = rawMeta;
    for (let i = 0; i < 3; i++) {
        if (typeof meta !== 'string') break;
        const text = meta.trim();
        if (!text) return {};
        try {
            meta = JSON.parse(text);
        } catch {
            break;
        }
    }

    if (!meta || typeof meta !== 'object' || Array.isArray(meta)) return {};

    const merged = {};
    const visit = (node) => {
        if (!node || typeof node !== 'object' || Array.isArray(node)) return;

        Object.entries(node).forEach(([k, v]) => {
            if (v === null || v === undefined) return;

            if (typeof v === 'string') {
                const text = v.trim();
                if ((text.startsWith('{') && text.endsWith('}')) || (text.startsWith('[') && text.endsWith(']'))) {
                    try {
                        const parsed = JSON.parse(text);
                        if (parsed && typeof parsed === 'object') {
                            visit(parsed);
                        }
                    } catch {}
                }
                merged[k] = text;
                return;
            }

            if (typeof v === 'object' && !Array.isArray(v)) {
                visit(v);
                return;
            }

            merged[k] = v;
        });
    };

    visit(meta);
    return merged;
};

const normalizeGroupKey = (key) => String(key || '').toLowerCase().replace(/[^a-z0-9]/g, '');

const buildMetaLookup = (asset) => {
    const merged = {
        ...(asset && typeof asset === 'object' ? asset : {}),
        ...(parseMetaForGrouping(asset?.meta_info)),
    };
    const lookup = {};

    Object.entries(merged).forEach(([key, value]) => {
        if (value === null || value === undefined || typeof value === 'object') return;
        const text = String(value).trim();
        if (!text) return;
        lookup[normalizeGroupKey(key)] = text;
    });

    return lookup;
};

const pickMetaValue = (lookup, keys = []) => {
    for (const key of keys) {
        const value = lookup?.[normalizeGroupKey(key)];
        if (value === null || value === undefined) continue;
        const text = String(value).trim();
        if (!text || text.toLowerCase() === 'null' || text.toLowerCase() === 'undefined') continue;
        return text;
    }
    return '';
};

const hasAnyLookupValue = (lookup, keys = []) => {
    for (const key of keys) {
        const value = lookup?.[normalizeGroupKey(key)];
        if (value === null || value === undefined) continue;
        const text = String(value).trim();
        if (!text || text.toLowerCase() === 'null' || text.toLowerCase() === 'undefined') continue;
        return true;
    }
    return false;
};

const stringifyMetaValue = (value) => {
    if (value === null || value === undefined) return '';
    if (typeof value === 'string') return value;
    if (typeof value === 'number' || typeof value === 'boolean') return String(value);
    try {
        return JSON.stringify(value);
    } catch {
        return String(value);
    }
};

const formatMetadataEntry = (key, value, metaInfo) => {
    const rawKey = String(key || '');
    const normalizedKey = rawKey.trim().toLowerCase();
    if (!rawKey) return null;
    if (normalizedKey === 'provider_alias') return null;

    const providerCode = String(value || '').trim();
    const providerAlias = String(metaInfo?.provider_alias || '').trim();
    if (normalizedKey === 'provider' && providerAlias) {
        return {
            key: rawKey,
            label: rawKey,
            value: providerAlias,
            suffix: providerCode && providerCode !== providerAlias ? providerCode : '',
        };
    }

    return {
        key: rawKey,
        label: rawKey,
        value: stringifyMetaValue(value),
        suffix: '',
    };
};

const decodeSafe = (value) => {
    const raw = String(value || '').trim();
    if (!raw) return '';
    try {
        return decodeURIComponent(raw);
    } catch {
        return raw;
    }
};

const inferLabelFromFilename = (filename, mode) => {
    const name = decodeSafe(String(filename || '').trim());
    if (!name) return '';

    if (mode === 'subject') {
        const subjectMatch = name.match(/^subject_subject_(.+?)_gen_/i);
        if (subjectMatch?.[1]) return subjectMatch[1].replace(/_/g, ' ').trim();
    }

    if (mode === 'shot') {
        const shotMatch = name.match(/^(start_frame|end_frame|video)_shot_(.+?)_gen_/i);
        if (shotMatch?.[2]) return shotMatch[2].replace(/_/g, ' ').trim();
    }

    return '';
};

const inferRecencyBucket = (createdAt) => {
    const ts = Date.parse(String(createdAt || '').trim());
    if (!Number.isFinite(ts)) return 'unknown';
    const diffDays = Math.floor((Date.now() - ts) / (1000 * 60 * 60 * 24));
    if (diffDays <= 7) return 'recent_7d';
    if (diffDays <= 30) return 'recent_30d';
    return 'older';
};

const inferTypeBucket = (assetType) => {
    const category = getAssetCategory(assetType);
    if (category === 'image') return 'images';
    if (category === 'video') return 'videos';
    return 'others';
};

const inferLocalFolderLabel = (asset) => {
    const path = String(
        asset?.meta_info?.local_path || asset?.local_path || asset?.remark || ''
    ).replace(/\\/g, '/');
    if (!path || path === 'Local file') return '';
    const parts = path.split('/').filter(Boolean);
    if (!parts.length) return '';
    if (parts.length === 1) return 'Local Files';
    return `Local/${parts[0]}`;
};

const normalizeDisplayText = (value) => String(value || '').replace(/[_\-]+/g, ' ').trim();

const extractLastNumber = (value) => {
    const text = String(value || '');
    const match = text.match(/(\d+)(?!.*\d)/);
    return match ? Number(match[1]) : Number.POSITIVE_INFINITY;
};

const compareNaturalText = (a, b) => {
    const left = String(a || '').trim();
    const right = String(b || '').trim();
    return left.localeCompare(right, undefined, { numeric: true, sensitivity: 'base' });
};

const normalizeSubjectType = (value) => {
    const text = String(value || '').trim().toLowerCase();
    if (!text) return 'other';
    if (text.includes('character') || text.includes('role') || text.includes('人物') || text.includes('角色')) return 'character';
    if (text.includes('environment') || text.includes('scene') || text.includes('场景') || text.includes('环境')) return 'environment';
    if (text.includes('prop') || text.includes('道具') || text.includes('物件')) return 'prop';
    return 'other';
};

const inferSceneLabelFromShotText = (value) => {
    const text = String(value || '').trim();
    if (!text) return '';
    const upper = text.toUpperCase();
    const epScene = upper.match(/(EP\d{1,3}_SC\d{1,3})/);
    if (epScene?.[1]) return epScene[1];
    const sceneOnly = upper.match(/(SC\d{1,3})/);
    if (sceneOnly?.[1]) return sceneOnly[1];
    return '';
};

const buildGroupingContext = (asset) => {
    const lookup = buildMetaLookup(asset);

    const projectId = pickMetaValue(lookup, [
        'project_id', 'projectid', 'project', 'proj_id', 'projid',
    ]);
    const projectName = pickMetaValue(lookup, [
        'project_title', 'projecttitle', 'project_name', 'projectname', 'project',
    ]);

    const episodeId = pickMetaValue(lookup, [
        'episode_id', 'episodeid', 'current_episode_id', 'currentepisodeid',
    ]);
    const episodeTitle = pickMetaValue(lookup, [
        'episode_title', 'episodetitle', 'episode_name', 'episodename',
    ]);

    const subjectId = pickMetaValue(lookup, [
        'entity_id', 'entityid', 'subject_id', 'subjectid', 'character_id', 'characterid',
    ]);
    const subjectName = pickMetaValue(lookup, [
        'entity_name', 'entityname', 'subject_name', 'subjectname', 'character_name', 'charactername',
    ]);
    const subjectTypeRaw = pickMetaValue(lookup, [
        'entity_type', 'entitytype', 'subject_type', 'subjecttype', 'type',
    ]);

    const shotId = pickMetaValue(lookup, [
        'shot_id', 'shotid', 'current_shot_id', 'currentshotid', 'origin_shot_id', 'originshotid',
    ]);
    const shotNo = pickMetaValue(lookup, [
        'shot_number', 'shotnumber', 'shot_no', 'shotno', 'current_shot_number', 'currentshotnumber',
    ]);
    const sceneId = pickMetaValue(lookup, [
        'scene_id', 'sceneid', 'current_scene_id', 'currentsceneid',
    ]);
    const sceneNo = pickMetaValue(lookup, [
        'scene_no', 'sceneno', 'scene_code', 'scenecode', 'scene_number', 'scenenumber',
    ]);
    const sceneName = pickMetaValue(lookup, [
        'scene_name', 'scenename', 'scene_title', 'scenetitle',
    ]);

    const inferredSubject = inferLabelFromFilename(asset?.filename, 'subject');
    const inferredShot = inferLabelFromFilename(asset?.filename, 'shot');
    const localFolderLabel = asset?.__is_local ? inferLocalFolderLabel(asset) : '';

    const hasShotSignals = Boolean(shotId || shotNo || inferredShot) || hasAnyLookupValue(lookup, [
        'scene_id', 'sceneid', 'scene_code', 'scenecode',
        'start_frame', 'startframe', 'end_frame', 'endframe',
        'video_url', 'videourl', 'shot_logic_cn', 'shotlogiccn',
        'keyframes', 'technical_notes',
    ]);

    const hasSubjectSignalsRaw = Boolean(subjectId || subjectName || inferredSubject) || hasAnyLookupValue(lookup, [
        'subject', 'entity', 'entity_type', 'character',
        'subject_prompt', 'entity_prompt', 'character_prompt',
    ]);
    const hasSubjectSignals = !hasShotSignals && hasSubjectSignalsRaw;

    const projectLabel = projectName
        ? normalizeDisplayText(projectName)
        : projectId
            ? `Project ${projectId}`
            : localFolderLabel || (asset?.__is_local ? 'Local Files' : '');

    const subjectLabel = subjectName
        ? normalizeDisplayText(subjectName)
        : subjectId
            ? `Entity ${subjectId}`
            : inferredSubject
                ? normalizeDisplayText(inferredSubject)
                : '';

    const shotBase = shotNo || shotId || inferredShot;
    const shotLabel = shotBase
        ? `Shot ${normalizeDisplayText(shotBase).replace(/^shot\s+/i, '')}`
        : '';

    const inferredScene = inferSceneLabelFromShotText(sceneNo || sceneId || shotNo || shotId || inferredShot);
    const sceneBase = sceneName || sceneNo || sceneId || inferredScene;
    const sceneLabel = sceneBase
        ? `Scene ${normalizeDisplayText(sceneBase).replace(/^scene\s+/i, '')}`
        : '';

    const subjectType = normalizeSubjectType(subjectTypeRaw);
    const episodeLabel = episodeTitle
        ? normalizeDisplayText(episodeTitle)
        : episodeId
            ? `Episode ${episodeId}`
            : '';

    return {
        projectLabel,
        episodeLabel,
        subjectLabel,
        subjectType,
        sceneLabel,
        shotLabel,
        isShotContent: hasShotSignals,
        isSubjectContent: hasSubjectSignals,
    };
};


const AssetItem = React.memo(({ asset, onClick, onDelete, isManageMode, isSelected, onToggleSelect, onReportError, t, isSource, isDependent }) => {
    // console.log(`AssetItem render - id: ${asset.id}, isSource: ${isSource}, isDependent: ${isDependent}`);
    const cardRef = useRef(null);
    const videoRef = React.useRef(null);
    const [isPlaying, setIsPlaying] = useState(false);
    const [isError, setIsError] = useState(() => isKnownBrokenLegacyUrl(asset?.url));
    const [isNearViewport, setIsNearViewport] = useState(false);
    const category = getAssetCategory(asset.type);

    useEffect(() => {
        setIsNearViewport(false);
    }, [asset?.id, asset?.url]);

    useEffect(() => {
        const node = cardRef.current;
        if (!node || isNearViewport || isError) return;

        if (typeof IntersectionObserver === 'undefined') {
            setIsNearViewport(true);
            return;
        }

        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        setIsNearViewport(true);
                    }
                });
            },
            {
                rootMargin: '320px 0px',
                threshold: 0.01,
            }
        );

        observer.observe(node);
        return () => observer.disconnect();
    }, [isNearViewport, isError]);

    React.useEffect(() => {
        if (isError && onReportError) {
            onReportError(asset.id);
        }
    }, [isError, asset.id, onReportError]);

    const handleMouseEnter = async () => {
        if (!isManageMode && category === 'video' && videoRef.current && !isError && isNearViewport) {
            try {
                videoRef.current.currentTime = 0;
                await videoRef.current.play();
                setIsPlaying(true);
            } catch (err) {
                // Auto-play might be prevented
            }
        }
    };

    const handleMouseLeave = () => {
        if (!isManageMode && category === 'video' && videoRef.current && !isError) {
            videoRef.current.pause();
            videoRef.current.currentTime = 0;
            setIsPlaying(false);
        }
    };
    
    // ... handleClick ...
    const handleClick = (e) => {
        if (isManageMode) {
            e.stopPropagation();
            onToggleSelect(asset.id);
        } else {
            onClick(asset);
        }
    };

    return (
        <div 
            ref={cardRef}
            onClick={handleClick}
            onMouseEnter={handleMouseEnter}
            onMouseLeave={handleMouseLeave}
             className={`group relative isolate aspect-square bg-card rounded-xl border overflow-hidden cursor-pointer transition-all hover:scale-[1.02] shadow-sm transform-gpu ${isSelected ? 'border-primary ring-2 ring-primary ring-offset-2 ring-offset-black' : 'border-white/5 hover:border-primary/50'}`}
        >
            {/* Always visible dependency badges at the top-left */}
            <div className="absolute top-2 left-2 z-50 flex flex-col gap-1 pointer-events-none">
                {isDependent && (
                    <span className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded border border-purple-300/40 text-purple-200 bg-purple-500/80 backdrop-blur-sm shadow-sm pointer-events-auto" title={t('基于其它资产生成', 'Derived from other assets')}>
                        <LinkIcon size={10} />
                        {t('有依赖', 'Has Dependency')}
                    </span>
                )}
                {isSource && (
                    <span className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded border border-emerald-300/40 text-emerald-200 bg-emerald-500/80 backdrop-blur-sm shadow-sm pointer-events-auto" title={t('作为其它资产的源', 'Source for other assets')}>
                        <LinkIcon size={10} />
                        {t('被依赖', 'Depended')}
                    </span>
                )}
            </div>

            {isError ? (
                <div className="w-full h-full flex flex-col items-center justify-center bg-white/5 text-muted-foreground gap-2">
                    <AlertTriangle size={24} className="opacity-50" />
                    <span className="text-[10px] uppercase font-bold opacity-50">{t('资源不存在', 'Not Found')}</span>
                </div>
            ) : category === 'image' ? (
                <SafeImage 
                    src={asset.url}
                    className="w-full h-full object-cover bg-black/20" 
                    alt="asset" 
                    onError={() => setIsError(true)}
                />
            ) : (
                <div className="relative w-full h-full bg-[#151515]">
                    {!isPlaying && (
                        <div className="absolute inset-0 w-full h-full z-0">
                            <SafeImage 
                                src={asset.url}
                                className="w-full h-full object-cover" 
                                alt="video thumb" 
                            />
                        </div>
                    )}
                    <video 
                        ref={videoRef}
                        src={isNearViewport ? getFullUrl(asset.url) : undefined}
                        className={`absolute inset-0 w-full h-full object-cover transition-opacity duration-300 z-10 ${isPlaying ? 'opacity-100' : 'opacity-0'}`} 
                        preload="none"
                        muted
                        loop
                        playsInline
                        onError={() => setIsError(true)}
                    />
                    <div className={`absolute inset-0 flex items-center justify-center pointer-events-none transition-opacity z-20 duration-300 ${isPlaying ? 'opacity-0' : 'opacity-100'}`}>
                        <Video className="w-6 h-6 text-white" />
                    </div>
                </div>
            )}
            
            {/* Selection Overlay */}
            {isManageMode && (
                <div className={`absolute top-2 right-2 z-20 transition-transform ${isSelected ? 'scale-100' : 'scale-90 opacity-70 hover:opacity-100'}`}>
                    <div className={`p-1 rounded-full ${isSelected ? 'bg-primary text-black' : 'bg-black/50 text-white border border-white/20'}`}>
                        <CheckCircle size={18} className={isSelected ? 'fill-current' : ''} />
                    </div>
                </div>
            )}
            
            <div className="absolute inset-0 z-30 bg-black/60 opacity-0 group-hover:opacity-100 transition-opacity flex flex-col justify-end p-4 pointer-events-none">
                <div className="flex justify-between items-end pointer-events-auto">
                    <div>
                        <div className="text-xs text-white/70 truncate w-24">{asset.filename || t('未命名', 'Untitled')}</div>
                        <div className="text-[10px] text-white/40 uppercase flex items-center gap-2">
                             {asset.type}
                             {asset.meta_info?.resolution && <span className="bg-white/10 px-1 rounded text-white/60">{asset.meta_info.resolution}</span>}
                        </div>
                    </div>
                    {!isManageMode && (
                        <button 
                            onClick={(e) => onDelete(asset.id, e)}
                            className="p-1.5 bg-red-500/20 text-red-400 rounded-md hover:bg-red-500 hover:text-white transition-colors"
                        >
                            <Trash2 size={14} />
                        </button>
                    )}
                </div>
            </div>
        </div>
    );
});

const AssetsLibrary = ({ projectId = null, currentEpisodeId = null, projectOptionsProp = [] }) => {
    const uiLang = getUiLang();
    const t = (zh, en) => tUI(uiLang, zh, en);
    const { addLog } = useLog();
    
    
    
    const [assets, setAssets] = useState([]);
    const [projectOptions, setProjectOptions] = useState([]);
    const [episodeOptions, setEpisodeOptions] = useState([]);
    const [scopeProjectId, setScopeProjectId] = useState(() => String(projectId || '').trim());
    const [scopeEpisodeId, setScopeEpisodeId] = useState(() => String(currentEpisodeId || '').trim());
    const [isSourceIds, setIsSourceIds] = useState(new Set());
    const [isDependentIds, setIsDependentIds] = useState(new Set());
    const [filter, setFilter] = useState('all'); // all, image, video
    const [groupBy, setGroupBy] = useState('episode'); // none, project, episode, subject, shot
    const [sortOrder, setSortOrder] = useState('desc'); // desc (newest first), asc (oldest first)
    const [loading, setLoading] = useState(false);
    const [selectedAsset, setSelectedAsset] = useState(null); 
    const [isUploadOpen, setIsUploadOpen] = useState(false);
    const [localAssets, setLocalAssets] = useState([]);
    const [showLocalRestoreHint, setShowLocalRestoreHint] = useState(false);
    const localObjectUrlsRef = React.useRef(new Set());
    const localDirInputRef = React.useRef(null);
    
    // Manage Mode State
    const [isManageMode, setIsManageMode] = useState(false);
    const [selectedIds, setSelectedIds] = useState(new Set());
    const [isDownloadingSelected, setIsDownloadingSelected] = useState(false);
    const brokenAssetsRef = React.useRef(new Set());

    const handleReportError = React.useCallback((id) => {
        brokenAssetsRef.current.add(id);
    }, []);

    const handleSelectBroken = () => {
        if (brokenAssetsRef.current.size === 0) {
            addLog("No broken assets detected yet (scroll to load them).");
            return;
        }
        const newSet = new Set(selectedIds);
        brokenAssetsRef.current.forEach(id => newSet.add(id));
        setSelectedIds(newSet);
        addLog(`Selected ${brokenAssetsRef.current.size} broken assets.`);
    };

    useEffect(() => {
        setScopeProjectId(String(projectId || '').trim());
    }, [projectId]);

    useEffect(() => {
        setScopeEpisodeId(String(currentEpisodeId || '').trim());
    }, [currentEpisodeId]);

    useEffect(() => {
        const normalizedPropProjects = Array.isArray(projectOptionsProp) ? projectOptionsProp : [];
        if (normalizedPropProjects.length > 0) {
            setProjectOptions(normalizedPropProjects);
        }
    }, [projectOptionsProp]);

    useEffect(() => {
        const loadProjectsForScope = async () => {
            const normalizedPropProjects = Array.isArray(projectOptionsProp) ? projectOptionsProp : [];
            if (normalizedPropProjects.length > 0) {
                setProjectOptions(normalizedPropProjects);
                return;
            }
            try {
                const rows = await fetchProjects(0, 200, { summary: true });
                const normalized = Array.isArray(rows) ? rows : [];
                setProjectOptions(normalized);
            } catch (e) {
                console.warn('Failed to load project scope options', e);
            }
        };
        loadProjectsForScope();
    }, [projectOptionsProp]);

    useEffect(() => {
        const stableProjectId = String(scopeProjectId || '').trim();
        if (!stableProjectId) {
            setEpisodeOptions([]);
            setScopeEpisodeId('');
            return;
        }

        const loadEpisodesForScope = async () => {
            try {
                const rows = await fetchEpisodes(stableProjectId);
                const normalized = Array.isArray(rows) ? rows : [];
                setEpisodeOptions(normalized);
                setScopeEpisodeId((prev) => {
                    const stablePrev = String(prev || '').trim();
                    if (!stablePrev) return '';
                    const exists = normalized.some((item) => String(item?.id || '').trim() === stablePrev);
                    return exists ? stablePrev : '';
                });
            } catch (e) {
                console.warn('Failed to load episode scope options', e);
                setEpisodeOptions([]);
            }
        };

        loadEpisodesForScope();
    }, [scopeProjectId]);

    useEffect(() => {
        try {
            const remembered = localStorage.getItem(LOCAL_DIR_RESTORE_HINT_KEY);
            if (remembered === '1') {
                setShowLocalRestoreHint(true);
            }
        } catch {}
        return () => {
            localObjectUrlsRef.current.forEach((url) => {
                try { URL.revokeObjectURL(url); } catch {}
            });
            localObjectUrlsRef.current.clear();
        };
    }, []);

    useEffect(() => {
        loadAssets();
    }, [scopeProjectId, scopeEpisodeId]);

    const clearLocalAssets = React.useCallback(() => {
        localObjectUrlsRef.current.forEach((url) => {
            try { URL.revokeObjectURL(url); } catch {}
        });
        localObjectUrlsRef.current.clear();
        setLocalAssets([]);
    }, []);

    const buildLocalAsset = React.useCallback((file, relativePath = '') => {
        const category = file.type?.startsWith('video') ? 'video' : (file.type?.startsWith('image') ? 'image' : 'unknown');
        if (category === 'unknown') return null;

        const objectUrl = URL.createObjectURL(file);
        localObjectUrlsRef.current.add(objectUrl);
        const now = new Date().toISOString();
        const rel = String(relativePath || file.webkitRelativePath || file.name || '').trim();
        const idSeed = `${rel}|${file.size}|${file.lastModified}|${file.type}`;

        return {
            id: `local:${idSeed}`,
            url: objectUrl,
            type: category,
            filename: file.name,
            created_at: now,
            remark: rel || 'Local file',
            meta_info: {
                source: 'local-directory',
                local_path: rel,
                mime_type: file.type,
                size_bytes: file.size,
            },
            __is_local: true,
        };
    }, []);

    const loadLocalAssetsFromFiles = React.useCallback((fileList) => {
        const files = Array.from(fileList || []);
        if (!files.length) {
            addLog('No local files selected.');
            return;
        }

        clearLocalAssets();
        const parsed = files
            .map((file) => buildLocalAsset(file, file.webkitRelativePath || file.name))
            .filter(Boolean);
        setLocalAssets(parsed);
        try { localStorage.setItem(LOCAL_DIR_RESTORE_HINT_KEY, '1'); } catch {}
        setShowLocalRestoreHint(false);
        addLog(`Loaded ${parsed.length} local assets from selected directory.`);
    }, [addLog, buildLocalAsset, clearLocalAssets]);

    const pickLocalDirectory = async () => {
        try {
            if (window.showDirectoryPicker) {
                const dirHandle = await window.showDirectoryPicker();
                clearLocalAssets();
                const collected = [];

                const walk = async (handle, basePath = '') => {
                    for await (const [name, entry] of handle.entries()) {
                        const nextPath = basePath ? `${basePath}/${name}` : name;
                        if (entry.kind === 'directory') {
                            await walk(entry, nextPath);
                        } else if (entry.kind === 'file') {
                            const file = await entry.getFile();
                            const item = buildLocalAsset(file, nextPath);
                            if (item) collected.push(item);
                        }
                    }
                };

                await walk(dirHandle);
                setLocalAssets(collected);
                try { localStorage.setItem(LOCAL_DIR_RESTORE_HINT_KEY, '1'); } catch {}
                setShowLocalRestoreHint(false);
                addLog(`Loaded ${collected.length} local assets from selected directory.`);
                return;
            }

            if (localDirInputRef.current) {
                localDirInputRef.current.value = '';
                localDirInputRef.current.click();
                return;
            }

            addLog('Local directory picker is not supported by this browser.', 'error');
        } catch (e) {
            if (String(e?.name || '').toLowerCase() === 'aborterror') {
                return;
            }
            addLog(`Failed to read local directory: ${e.message}`, 'error');
        }
    };

    const loadAssets = async () => {
        setLoading(true);
        try {
            const scopedParams = {};
            if (scopeProjectId) {
                scopedParams.project_id = scopeProjectId;
                scopedParams.current_project_asset = 'all';
            }
            if (scopeEpisodeId) {
                scopedParams.episode_id = scopeEpisodeId;
            }

            const data = await fetchAssets(scopedParams);
            // Ensure meta_info is always an object
            const cleanData = data.map(a => {
                let meta = a.meta_info;
                if (typeof meta === 'string') {
                    try { meta = JSON.parse(meta); } catch (e) { meta = {}; }
                }
                return { ...a, meta_info: meta || {} };
            });
            setAssets(cleanData);

            try {
                const depPayload = await fetchUnreferencedAssetIds();
                if (depPayload) {
                    setIsSourceIds(new Set((depPayload.is_source_ids || []).map(Number)));
                    setIsDependentIds(new Set((depPayload.is_dependent_ids || []).map(Number)));
                }
            } catch(e) {
                console.warn('Failed to load dependency metadata', e);
            }

            addLog(`Loaded ${cleanData.length} assets from library.`);
        } catch (e) {
            console.error("Failed to load assets", e);
            addLog(`Error loading assets: ${e.message}`, 'error');
        } finally {
            setLoading(false);
        }
    };

    const handleDelete = async (id, e) => {
        e.stopPropagation();

        if (String(id).startsWith('local:')) {
            const target = localAssets.find((a) => a.id === id);
            if (target?.url && String(target.url).startsWith('blob:')) {
                try { URL.revokeObjectURL(target.url); } catch {}
                localObjectUrlsRef.current.delete(target.url);
            }
            setLocalAssets((prev) => prev.filter((a) => a.id !== id));
            if (selectedAsset?.id === id) setSelectedAsset(null);
            addLog(`Removed local asset ${id}.`);
            return;
        }

        if (!await confirmUiMessage("Are you sure you want to delete this asset?")) return;
        try {
            await deleteAsset(id);
            setAssets(prev => prev.filter(a => a.id !== id));
            if (selectedAsset?.id === id) setSelectedAsset(null);
            addLog(`Deleted asset ID ${id}.`);
        } catch (e) {
            console.error("Delete failed", e);
            addLog(`Failed to delete asset: ${e.message}`, 'error');
        }
    };

    const toggleSelect = (id) => {
        const newSet = new Set(selectedIds);
        if (newSet.has(id)) newSet.delete(id);
        else newSet.add(id);
        setSelectedIds(newSet);
    };

    const runBatchDelete = async (idsToDelete) => {
        try {
            const idsList = Array.isArray(idsToDelete) ? idsToDelete : Array.from(idsToDelete);
            const localIds = idsList.filter((id) => String(id).startsWith('local:'));
            const remoteIds = idsList.filter((id) => !String(id).startsWith('local:'));

            if (remoteIds.length > 0) {
                await deleteAssetsBatch(remoteIds);
                setAssets(prev => prev.filter(a => !remoteIds.includes(a.id)));
            }

            if (localIds.length > 0) {
                setLocalAssets((prev) => {
                    prev.forEach((item) => {
                        if (localIds.includes(item.id) && item.url && String(item.url).startsWith('blob:')) {
                            try { URL.revokeObjectURL(item.url); } catch {}
                            localObjectUrlsRef.current.delete(item.url);
                        }
                    });
                    return prev.filter((a) => !localIds.includes(a.id));
                });
            }

            setSelectedIds(prev => {
                const newSet = new Set(prev);
                idsList.forEach(id => newSet.delete(id));
                return newSet;
            });
            addLog(`Successfully deleted ${idsList.length} assets.`);
        } catch (e) {
            console.error("Batch delete failed", e);
            addLog(`Failed to delete assets: ${e.message}`, 'error');
        }
    };

    const handleDeleteSelected = async () => {
        if (selectedIds.size === 0) return;
        if (!await confirmUiMessage(`Delete ${selectedIds.size} selected assets? Files will be removed.`)) return;
        await runBatchDelete(selectedIds);
    };

    const handleDownloadSelected = async () => {
        const ids = Array.from(selectedIds || []);
        if (ids.length === 0) return;

        const allAssets = [...assets, ...localAssets];
        const selectedAssets = allAssets.filter((item) => ids.includes(item.id));
        if (selectedAssets.length === 0) return;

        setIsDownloadingSelected(true);
        let successCount = 0;
        let failCount = 0;

        for (let i = 0; i < selectedAssets.length; i++) {
            const asset = selectedAssets[i];
            const src = getFullUrl(asset.url);
            if (!src) {
                failCount += 1;
                continue;
            }

            const filename = inferDownloadName(asset, i);
            try {
                const response = await fetch(src, { credentials: 'include' });
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                const blob = await response.blob();
                const objectUrl = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = objectUrl;
                a.download = filename;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                URL.revokeObjectURL(objectUrl);
                successCount += 1;
            } catch (e) {
                try {
                    const a = document.createElement('a');
                    a.href = src;
                    a.download = filename;
                    a.target = '_blank';
                    a.rel = 'noopener noreferrer';
                    document.body.appendChild(a);
                    a.click();
                    document.body.removeChild(a);
                    successCount += 1;
                } catch {
                    failCount += 1;
                }
            }
        }

        setIsDownloadingSelected(false);
        addLog(`Download selected complete. success=${successCount}, failed=${failCount}`);
    };

    const handleDeleteFiltered = async () => {
        const ids = filteredAssets.map(a => a.id);
        if (ids.length === 0) return;
        if (!await confirmUiMessage(`Delete ALL ${ids.length} currently filtered assets?`)) return;
        await runBatchDelete(ids);
    };

    const handleSelectOld = () => {
        const weekAgo = new Date();
        weekAgo.setDate(weekAgo.getDate() - 7);
        
        const oldAssets = filteredAssets.filter(a => {
            if (!a.created_at) return false;
            return new Date(a.created_at) < weekAgo;
        });
        
        if (oldAssets.length === 0) {
            addLog("No assets older than 1 week found in current view.");
            return;
        }
        
        const newSet = new Set(selectedIds);
        oldAssets.forEach(a => newSet.add(a.id));
        setSelectedIds(newSet);
        addLog(`Selected ${oldAssets.length} assets older than 7 days.`);
    };

    const handleSelectUnreferenced = async () => {
        try {
            const payload = await fetchUnreferencedAssetIds();
            const unreferencedIds = new Set((payload?.unreferenced_ids || []).map((id) => Number(id)));
            const targets = filteredAssets.filter((asset) => !String(asset.id).startsWith('local:') && unreferencedIds.has(Number(asset.id)));

            if (targets.length === 0) {
                addLog('No unreferenced assets found in current view.');
                return;
            }

            const newSet = new Set(selectedIds);
            targets.forEach((asset) => newSet.add(asset.id));
            setSelectedIds(newSet);
            addLog(`Selected ${targets.length} unreferenced assets (not used by current subject/shot image/video).`);
        } catch (e) {
            addLog(`Failed to select unreferenced assets: ${e.message}`, 'error');
        }
    };

    const derivedProjectOptions = React.useMemo(() => {
        const map = new Map();
        (assets || []).forEach((asset) => {
            const lookup = buildMetaLookup(asset);
            const value = pickMetaValue(lookup, ['project_id', 'projectid', 'project', 'proj_id', 'projid']);
            if (!value) return;
            const label = pickMetaValue(lookup, ['project_title', 'projecttitle', 'project_name', 'projectname']) || `${t('项目', 'Project')} #${value}`;
            if (!map.has(String(value))) {
                map.set(String(value), { id: String(value), title: label });
            }
        });
        return Array.from(map.values()).sort((a, b) => compareNaturalText(a.title, b.title));
    }, [assets, t]);

    const mergedProjectOptions = React.useMemo(() => {
        const map = new Map();
        (Array.isArray(projectOptions) ? projectOptions : []).forEach((project) => {
            const value = String(project?.id || '').trim();
            if (!value) return;
            map.set(value, project);
        });
        derivedProjectOptions.forEach((project) => {
            const value = String(project?.id || '').trim();
            if (!value || map.has(value)) return;
            map.set(value, project);
        });
        return Array.from(map.values()).sort((a, b) => compareNaturalText(a?.title, b?.title));
    }, [derivedProjectOptions, projectOptions]);

    const derivedEpisodeOptions = React.useMemo(() => {
        const map = new Map();
        const stableScopeProjectId = String(scopeProjectId || '').trim();
        (assets || []).forEach((asset) => {
            const lookup = buildMetaLookup(asset);
            const assetProjectId = pickMetaValue(lookup, ['project_id', 'projectid', 'project', 'proj_id', 'projid']);
            if (stableScopeProjectId && String(assetProjectId || '').trim() !== stableScopeProjectId) return;

            const value = pickMetaValue(lookup, ['episode_id', 'episodeid', 'current_episode_id', 'currentepisodeid']);
            if (!value) return;
            const label = pickMetaValue(lookup, ['episode_title', 'episodetitle', 'episode_name', 'episodename']) || `${t('分集', 'Episode')} #${value}`;
            if (!map.has(String(value))) {
                map.set(String(value), { id: String(value), title: label });
            }
        });
        return Array.from(map.values()).sort((a, b) => compareNaturalText(a.title, b.title));
    }, [assets, scopeProjectId, t]);

    const mergedEpisodeOptions = React.useMemo(() => {
        const map = new Map();
        (Array.isArray(episodeOptions) ? episodeOptions : []).forEach((episode) => {
            const value = String(episode?.id || '').trim();
            if (!value) return;
            map.set(value, episode);
        });
        derivedEpisodeOptions.forEach((episode) => {
            const value = String(episode?.id || '').trim();
            if (!value || map.has(value)) return;
            map.set(value, episode);
        });
        return Array.from(map.values()).sort((a, b) => compareNaturalText(a?.title, b?.title));
    }, [derivedEpisodeOptions, episodeOptions]);

    const filteredAssets = React.useMemo(() => {
        const mergedAssets = [...assets, ...localAssets];
        const list = mergedAssets.filter(a => {
            if (filter === 'all') return true;
            return getAssetCategory(a.type) === filter;
        });
        return list.sort((a, b) => {
             const tA = new Date(a.created_at || a.id).getTime ? new Date(a.created_at || 0).getTime() : 0; 
             // ID fallback is weak, assuming createdAt exists or backend provides it.
             // Usually created_at is ISO string. 
             const dateA = new Date(a.created_at || 0).getTime();
             const dateB = new Date(b.created_at || 0).getTime();
             return sortOrder === 'desc' ? dateB - dateA : dateA - dateB;
        });
    }, [assets, localAssets, filter, sortOrder]);

    useEffect(() => {
        if (!selectedAsset?.id) return;
        const mergedAssets = [...assets, ...localAssets];
        const latest = mergedAssets.find((item) => item.id === selectedAsset.id);
        if (!latest) {
            setSelectedAsset(null);
            return;
        }
        if (latest !== selectedAsset) {
            setSelectedAsset(latest);
        }
    }, [assets, localAssets, selectedAsset]);


    const [isScanning, setIsScanning] = useState(false);
    const [scanProgress, setScanProgress] = useState(0);
    const [isBackfillingMeta, setIsBackfillingMeta] = useState(false);

    const handleBackfillMetadata = async () => {
        if (isBackfillingMeta) return;
        setIsBackfillingMeta(true);
        try {
            const payload = { limit: 200 };
            if (scopeProjectId) payload.project_id = Number(scopeProjectId);
            if (scopeEpisodeId) payload.episode_id = Number(scopeEpisodeId);
            const res = await backfillAssetsMetadata(payload);
            await loadAssets();
            addLog(
                t(
                    `元数据回填完成：扫描 ${res.scanned || 0} 条，更新 ${res.updated || 0} 条，跳过 ${res.skipped || 0} 条。`,
                    `Metadata backfill done: scanned ${res.scanned || 0}, updated ${res.updated || 0}, skipped ${res.skipped || 0}.`
                ),
                (res.updated || 0) > 0 ? 'success' : 'info'
            );
        } catch (e) {
            console.error(e);
            addLog(t(`元数据回填失败：${e.message}`, `Metadata backfill failed: ${e.message}`), 'error');
        } finally {
            setIsBackfillingMeta(false);
        }
    };

    // Batch check valid URLs
    const handleScanBroken = async () => {
        if (isScanning) return;
        setIsScanning(true);
        setScanProgress(0);
        
        const assetsToCheck = filteredAssets;
        const total = assetsToCheck.length;
        const invalidIds = new Set();
        const batchSize = 10;
        
        for (let i = 0; i < total; i += batchSize) {
            const batch = assetsToCheck.slice(i, i + batchSize);
            await Promise.all(batch.map(async (asset) => {
                const url = getFullUrl(asset.url);
                try {
                    if (getAssetCategory(asset.type) === 'video') {
                         // Use fetch head for video if possible, else rely on error reporting later or just image check
                         // Simple fetch head might fail cors, so let's try fetch
                         const res = await fetch(url, { method: 'HEAD', mode: 'no-cors' }); 
                         // no-cors mode returns opaque response, so we can't check status.
                         // But if 404, it might still resolve.
                         // Better to just try standard fetch or skip video checking in this pass if problematic.
                         // Reverting to fetch head without no-cors, assuming user has access.
                         const check = await fetch(url, { method: 'HEAD' });
                         if (!check.ok) throw new Error(check.statusText);
                    } else {
                        await new Promise((resolve, reject) => {
                            const img = new window.Image();
                            img.onload = resolve;
                            img.onerror = reject;
                            img.src = url;
                        });
                    }
                } catch (e) {
                    invalidIds.add(asset.id);
                }
            }));
            setScanProgress(Math.round(((i + batchSize) / total) * 100));
            // Yield to main thread
            await new Promise(r => setTimeout(r, 10));
        }
        
        setIsScanning(false);
        setScanProgress(0);
        
        if (invalidIds.size > 0) {
            setSelectedIds(prev => new Set([...prev, ...invalidIds]));
            addLog(`Scan complete. Found ${invalidIds.size} broken assets.`);
        } else {
            addLog("Scan complete. No broken assets found.");
        }
    };

    const groupedSections = React.useMemo(() => {
        if (groupBy === 'none') return { 'All Assets': filteredAssets };
        
        const groups = {};
        const groupSortMeta = {};
        const globalKey = t('未分组', 'Global / Unsorted');
        
        filteredAssets.forEach(asset => {
            const context = buildGroupingContext(asset);
            
            let key = globalKey;

            if (groupBy === 'project') {
                if (context.projectLabel) key = context.projectLabel;
            } else if (groupBy === 'episode') {
                if (context.projectLabel && context.episodeLabel) {
                    key = `${context.projectLabel} · ${context.episodeLabel}`;
                } else if (context.episodeLabel) {
                    key = context.episodeLabel;
                }
            } else if (groupBy === 'subject') {
                if (!context.isShotContent && context.projectLabel && context.subjectLabel) {
                    const typeLabel = context.subjectType === 'character'
                        ? t('角色', 'Character')
                        : context.subjectType === 'environment'
                            ? t('环境', 'Environment')
                            : context.subjectType === 'prop'
                                ? t('道具', 'Prop')
                                : t('其他', 'Other');
                    key = context.episodeLabel
                        ? `${context.projectLabel} · ${context.episodeLabel} · ${typeLabel}`
                        : `${context.projectLabel} · ${typeLabel}`;
                }
            } else if (groupBy === 'shot') {
                if (!context.isSubjectContent && context.projectLabel && context.sceneLabel && context.shotLabel) {
                    key = context.episodeLabel
                        ? `${context.projectLabel} · ${context.episodeLabel} · ${context.sceneLabel} · ${context.shotLabel}`
                        : `${context.projectLabel} · ${context.sceneLabel} · ${context.shotLabel}`;
                }
            }

            if (key === globalKey) {
                return;
            }
            
            if (!groups[key]) groups[key] = [];
            groups[key].push(asset);

            if (groupBy === 'shot' && !groupSortMeta[key]) {
                groupSortMeta[key] = {
                    project: context.projectLabel || '',
                    scene: context.sceneLabel || '',
                    shot: context.shotLabel || '',
                };
            }
        });

        if (groupBy === 'shot') {
            const ordered = {};
            const sortedKeys = Object.keys(groups).sort((a, b) => {
                const left = groupSortMeta[a] || {};
                const right = groupSortMeta[b] || {};

                const projectCmp = compareNaturalText(left.project, right.project);
                if (projectCmp !== 0) return projectCmp;

                const leftSceneNo = extractLastNumber(String(left.scene || '').replace(/^scene\s+/i, ''));
                const rightSceneNo = extractLastNumber(String(right.scene || '').replace(/^scene\s+/i, ''));
                if (leftSceneNo !== rightSceneNo) return leftSceneNo - rightSceneNo;

                const sceneCmp = compareNaturalText(left.scene, right.scene);
                if (sceneCmp !== 0) return sceneCmp;

                const leftShotNo = extractLastNumber(String(left.shot || '').replace(/^shot\s+/i, ''));
                const rightShotNo = extractLastNumber(String(right.shot || '').replace(/^shot\s+/i, ''));
                if (leftShotNo !== rightShotNo) return leftShotNo - rightShotNo;

                return compareNaturalText(left.shot, right.shot);
            });

            sortedKeys.forEach((key) => {
                ordered[key] = groups[key];
            });
            return ordered;
        }
        
        return groups;
    }, [filteredAssets, groupBy, t]);


    return (
        <div className="h-full flex flex-col p-6 animate-in fade-in">
            {/* Header Controls */}
            <div className="flex flex-col gap-4 mb-6">
                 {!isManageMode ? (
                 <div className="flex justify-between items-center">
                    <div className="flex items-center gap-2">
                        <div className="flex space-x-2 bg-card/50 p-1 rounded-lg border border-white/5">
                            <button onClick={() => setFilter('all')} className={`px-4 py-2 rounded-md text-sm font-medium transition-all ${filter === 'all' ? 'bg-primary text-black' : 'text-muted-foreground hover:text-white'}`}>{t('全部', 'All')}</button>
                            <button onClick={() => setFilter('image')} className={`px-4 py-2 rounded-md text-sm font-medium transition-all flex items-center gap-2 ${filter === 'image' ? 'bg-primary text-black' : 'text-muted-foreground hover:text-white'}`}><Image size={16} /> {t('图片', 'Images')}</button>
                            <button onClick={() => setFilter('video')} className={`px-4 py-2 rounded-md text-sm font-medium transition-all flex items-center gap-2 ${filter === 'video' ? 'bg-primary text-black' : 'text-muted-foreground hover:text-white'}`}><Video size={16} /> {t('视频', 'Videos')}</button>
                        </div>
                        <button 
                            onClick={() => setSortOrder(prev => prev === 'desc' ? 'asc' : 'desc')}
                            className="p-2.5 rounded-lg bg-card/50 border border-white/5 text-muted-foreground hover:text-white hover:bg-white/10 transition-colors"
                            title={sortOrder === 'desc' ? t('排序：最新优先', 'Sort: Newest First') : t('排序：最旧优先', 'Sort: Oldest First')}
                        >
                            {sortOrder === 'desc' ? <ArrowDown size={18} /> : <ArrowUp size={18} />}
                        </button>
                    </div>
                    
                    <div className="flex items-center gap-3">
                        <select
                            value={scopeProjectId}
                            onChange={(e) => {
                                const nextProjectId = String(e.target.value || '').trim();
                                setScopeProjectId(nextProjectId);
                                setScopeEpisodeId('');
                            }}
                            className="px-3 py-2 bg-card border border-white/10 text-white rounded-lg hover:bg-white/5 transition-colors text-sm"
                        >
                            <option value="">{t('全部项目', 'All Projects')}</option>
                            {mergedProjectOptions.map((project) => (
                                <option key={project?.id} value={project?.id}>
                                    {project?.title || `${t('项目', 'Project')} #${project?.id}`}
                                </option>
                            ))}
                        </select>
                        <select
                            value={scopeEpisodeId}
                            onChange={(e) => setScopeEpisodeId(String(e.target.value || '').trim())}
                            disabled={!scopeProjectId}
                            className="px-3 py-2 bg-card border border-white/10 text-white rounded-lg hover:bg-white/5 transition-colors text-sm disabled:opacity-50 disabled:cursor-not-allowed"
                        >
                            <option value="">{t('全部分集', 'All Episodes')}</option>
                            {mergedEpisodeOptions.map((episode) => (
                                <option key={episode?.id} value={episode?.id}>
                                    {episode?.title || `${t('分集', 'Episode')} #${episode?.id}`}
                                </option>
                            ))}
                        </select>
                        <input
                            ref={localDirInputRef}
                            type="file"
                            className="hidden"
                            multiple
                            webkitdirectory=""
                            directory=""
                            onChange={(e) => loadLocalAssetsFromFiles(e.target.files)}
                        />
                        <button onClick={pickLocalDirectory} className="flex items-center gap-2 px-4 py-2 bg-card border border-white/10 text-white rounded-lg hover:bg-white/5 transition-colors">
                            <FolderOpen size={18} /> {t('读取本地目录', 'Read Local Folder')}
                        </button>
                        {localAssets.length > 0 && (
                            <button onClick={clearLocalAssets} className="flex items-center gap-2 px-3 py-2 bg-card border border-white/10 text-muted-foreground rounded-lg hover:text-white hover:bg-white/5 transition-colors">
                                <X size={16} /> {t('清空本地', 'Clear Local')}
                            </button>
                        )}
                        <button onClick={() => setIsManageMode(true)} className="flex items-center gap-2 px-4 py-2 bg-card border border-white/10 text-white rounded-lg hover:bg-white/5 transition-colors"><Settings size={18} /> {t('管理', 'Manage')}</button>
                        <button onClick={() => setIsUploadOpen(true)} className="flex items-center gap-2 px-4 py-2 bg-primary text-black rounded-lg hover:bg-primary/90 transition-colors font-bold"><Plus size={18} /> {t('添加素材', 'Add Asset')}</button>
                    </div>
                </div>
                ) : (
                    <div className="flex justify-between items-center bg-red-500/10 p-2 rounded-lg border border-red-500/20 animate-in fade-in slide-in-from-top-2">
                         <div className="flex items-center gap-4">
                             <span className="font-bold text-red-200 ml-2">{t('管理', 'Manage')}</span>
                             <div className="h-6 w-px bg-white/10"></div>
                             <button onClick={() => {
                                 const allIds = filteredAssets.map(a => a.id);
                                 if (selectedIds.size === allIds.length) setSelectedIds(new Set());
                                 else setSelectedIds(new Set(allIds));
                             }} className="text-sm hover:text-white text-white/70">
                                 {selectedIds.size === filteredAssets.length && filteredAssets.length > 0 ? t('取消全选', 'Deselect All') : t('全选', 'Select All')}
                             </button>
                             <span className="text-white/50 text-sm">{selectedIds.size} {t('已选择', 'selected')}</span>
                         </div>
                         <div className="flex items-center gap-2">
                             {isScanning ? (
                                <div className="px-3 py-1.5 text-xs flex items-center gap-2 bg-card border border-white/10 rounded min-w-[120px]">
                                    <Loader2 size={12} className="animate-spin text-yellow-500" />
                                    <div className="w-16 h-1 bg-white/10 rounded-full overflow-hidden">
                                        <div className="h-full bg-yellow-500 transition-all duration-300" style={{ width: `${scanProgress}%` }} />
                                    </div>
                                </div>
                             ) : (
                                 <button onClick={handleScanBroken} className="px-3 py-1.5 text-xs bg-card border border-white/10 hover:bg-white/5 rounded flex items-center gap-2 transition-colors text-yellow-500/80 hover:text-yellow-400" title={t('扫描并选中缺失文件', 'Scan & Select Missing Files')}>
                                     <AlertTriangle size={14} /> {t('扫描异常', 'Scan Broken')}
                                 </button>
                             )}
                             <button
                                 onClick={handleBackfillMetadata}
                                 disabled={isBackfillingMeta}
                                 className="px-3 py-1.5 text-xs bg-card border border-white/10 hover:bg-white/5 rounded flex items-center gap-2 transition-colors text-primary disabled:opacity-50"
                                 title={t('回填缺失的分辨率/尺寸/时长', 'Backfill missing resolution/size/duration')}
                             >
                                 {isBackfillingMeta ? <Loader2 size={14} className="animate-spin" /> : <Info size={14} />}
                                 {t('回填元数据', 'Backfill Metadata')}
                             </button>
                             <button onClick={handleSelectOld} className="px-3 py-1.5 text-xs bg-card border border-white/10 hover:bg-white/5 rounded flex items-center gap-2 transition-colors" title={t('选择 7 天前的文件', 'Select files > 7 days old')}>
                                 <Calendar size={14} /> {t('选择旧文件', 'Select Old')}
                             </button>
                             <button onClick={handleSelectUnreferenced} className="px-3 py-1.5 text-xs bg-card border border-white/10 hover:bg-white/5 rounded flex items-center gap-2 transition-colors" title={t('选中未被 subject 当前图和 shot 当前图片/视频引用的素材', 'Select assets not referenced by subject current image or shot current image/video')}>
                                 <LinkIcon size={14} /> {t('选中未引用', 'Select Unreferenced')}
                             </button>
                             <button onClick={handleDeleteFiltered} className="px-3 py-1.5 text-xs bg-card border border-white/10 hover:bg-white/5 rounded flex items-center gap-2 transition-colors" title={t('删除当前可见项', 'Delete All Visible')}>
                                 <Layers size={14} /> {t('筛选结果', 'Filtered')}
                             </button>
                             <button 
                                 onClick={handleDeleteSelected} 
                                 disabled={selectedIds.size === 0}
                                 className={`px-3 py-1.5 text-xs bg-red-500 text-white rounded flex items-center gap-2 transition-colors ${selectedIds.size===0 ? 'opacity-50 cursor-not-allowed' : 'hover:bg-red-600'}`}
                             >
                                 <Trash2 size={14} /> {t('删除', 'Delete')} ({selectedIds.size})
                             </button>
                             <button
                                 onClick={handleDownloadSelected}
                                 disabled={selectedIds.size === 0 || isDownloadingSelected}
                                 className={`px-3 py-1.5 text-xs bg-primary text-black rounded flex items-center gap-2 transition-colors ${selectedIds.size===0 || isDownloadingSelected ? 'opacity-50 cursor-not-allowed' : 'hover:bg-primary/90'}`}
                             >
                                 {isDownloadingSelected ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />} {t('下载所选', 'Download Selected')} ({selectedIds.size})
                             </button>
                             <div className="h-6 w-px bg-white/10 mx-2"></div>
                             <button onClick={() => { setIsManageMode(false); setSelectedIds(new Set()); }} className="p-1.5 hover:bg-white/10 rounded transition-colors"><X size={18}/></button>
                         </div>
                     </div>
                )}

                {/* Group By Controls */}
                <div className="flex items-center gap-2 overflow-x-auto pb-2 scrollbar-hide">
                    <span className="text-xs font-bold text-muted-foreground uppercase mr-2">{t('分组：', 'Group By:')}</span>
                    {[
                        { id: 'none', label: t('全部', 'All'), icon: Layers },
                        { id: 'project', label: t('项目', 'Project'), icon: Folder },
                        { id: 'episode', label: t('分集', 'Episode'), icon: Layers },
                        { id: 'subject', label: t('主体', 'Subject'), icon: User },
                        { id: 'shot', label: t('镜头', 'Shot'), icon: Film },
                    ].map(g => (
                         <button 
                            key={g.id}
                            onClick={() => setGroupBy(g.id)}
                            className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium border transition-all whitespace-nowrap ${groupBy === g.id ? 'bg-white text-black border-white' : 'bg-transparent text-muted-foreground border-white/10 hover:border-white/30'}`}
                        >
                            <g.icon size={12} /> {g.label}
                        </button>
                    ))}
                </div>
            </div>

            {showLocalRestoreHint && localAssets.length === 0 && (
                <div className="mb-4 p-3 rounded-lg border border-white/10 bg-card/50 flex items-center justify-between gap-3">
                    <div className="text-xs text-muted-foreground">
                        {t('检测到你之前使用过本地目录。可一键重新读取本地素材。', 'Detected previous local folder usage. Re-mount local media with one click.')}
                    </div>
                    <div className="flex items-center gap-2">
                        <button onClick={pickLocalDirectory} className="px-3 py-1.5 text-xs bg-white text-black rounded hover:bg-white/90 transition-colors">
                            {t('重新读取', 'Re-mount')}
                        </button>
                        <button onClick={() => setShowLocalRestoreHint(false)} className="px-2 py-1.5 text-xs text-muted-foreground hover:text-white transition-colors">
                            {t('关闭', 'Dismiss')}
                        </button>
                    </div>
                </div>
            )}

            {/* Grid */}
            <div className="flex-1 overflow-y-auto min-h-0 pr-2">
                {Object.entries(groupedSections).map(([sectionTitle, sectionAssets]) => (
                    sectionAssets.length > 0 && (
                        <div key={sectionTitle} className="mb-8">
                            <h3 className="text-sm font-bold text-white/50 uppercase mb-4 sticky top-0 bg-black/95 backdrop-blur py-2 z-10 border-b border-white/5 flex items-center gap-2">
                                {groupBy === 'project' && <Folder size={14} />}
                                {groupBy === 'episode' && <Layers size={14} />}
                                {groupBy === 'subject' && <User size={14} />}
                                {groupBy === 'shot' && <Film size={14} />}
                                {sectionTitle}
                                {isManageMode && (
                                    <button 
                                        onClick={() => {
                                            const groupIds = sectionAssets.map(a => a.id);
                                            const allSelected = groupIds.every(id => selectedIds.has(id));
                                            const newSet = new Set(selectedIds);
                                            if (allSelected) {
                                                groupIds.forEach(id => newSet.delete(id));
                                            } else {
                                                groupIds.forEach(id => newSet.add(id));
                                            }
                                            setSelectedIds(newSet);
                                        }} 
                                        className="ml-2 text-[10px] bg-white/5 hover:bg-white/10 px-2 py-0.5 rounded text-white/50 hover:text-white transition-colors uppercase tracking-wide"
                                    >
                                        {sectionAssets.every(a => selectedIds.has(a.id)) ? t('取消选择', 'Deselect') : t('全选', 'Select All')}
                                    </button>
                                )}
                                <span className="text-xs bg-white/10 text-white/50 px-2 py-0.5 rounded-full ml-auto">{sectionAssets.length}</span>
                            </h3>
                            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-6">
                                {sectionAssets.map(asset => (
                                    <AssetItem 
                                        key={asset.id} 
                                        asset={asset} 
                                        onClick={setSelectedAsset} 
                                        onDelete={handleDelete}
                                        isManageMode={isManageMode}
                                        isSelected={selectedIds.has(asset.id)}
                                        onToggleSelect={toggleSelect}
                                        onReportError={handleReportError}
                                        t={t}
                                        isSource={isSourceIds.has(Number(asset.id))}
                                        isDependent={isDependentIds.has(Number(asset.id))}
                                    />
                                ))}
                            </div>
                        </div>
                    )
                ))}
                
                {/* Empty State */}
                {filteredAssets.length === 0 && !loading && (
                    <div className="py-20 text-center text-muted-foreground border border-dashed border-white/10 rounded-xl">
                        <Image className="w-12 h-12 mx-auto mb-3 opacity-20" />
                        <p>{t('未找到素材，请先上传。', 'No assets found. Upload some!')}</p>
                    </div>
                )}
            </div>

            {/* Modals */}
            <AnimatePresence>
                {isUploadOpen && (
                    <UploadModal onClose={() => setIsUploadOpen(false)} onUploadSuccess={() => { loadAssets(); setIsUploadOpen(false); }} />
                )}
                {selectedAsset && (
                    <AssetDetailModal
                        asset={selectedAsset}
                        onClose={() => setSelectedAsset(null)}
                        onUpdate={(patchedAsset) => {
                            loadAssets();
                            if (patchedAsset) setSelectedAsset(patchedAsset);
                        }}
                    />
                )}
            </AnimatePresence>
        </div>
    );
};

const UploadModal = ({ onClose, onUploadSuccess }) => {
    const uiLang = getUiLang();
    const t = (zh, en) => tUI(uiLang, zh, en);
    const { addLog } = useLog();
    const [mode, setMode] = useState('file'); // file, url
    const [url, setUrl] = useState('');
    const [file, setFile] = useState(null);
    const [previewUrl, setPreviewUrl] = useState(null);
    const [meta, setMeta] = useState(null);
    const [type, setType] = useState('image');
    const [remark, setRemark] = useState('');
    const [uploading, setUploading] = useState(false);

    useEffect(() => {
        return () => {
            if (previewUrl) URL.revokeObjectURL(previewUrl);
        }
    }, [previewUrl]);

    const handleFileChange = (e) => {
        const selectedFile = e.target.files[0];
        if (!selectedFile) return;

        setFile(selectedFile);
        const objectUrl = URL.createObjectURL(selectedFile);
        setPreviewUrl(objectUrl);

        // Basic Meta
        const newMeta = {
            size: (selectedFile.size / 1024).toFixed(2) + ' KB',
            type: selectedFile.type,
            name: selectedFile.name
        };

        if (selectedFile.type.startsWith('image')) {
            setType('image');
            const img = new window.Image();
            img.onload = () => {
                setMeta({
                    ...newMeta,
                    resolution: `${img.width}x${img.height}`,
                    width: img.width,
                    height: img.height
                });
            };
            img.src = objectUrl;
        } else if (selectedFile.type.startsWith('video')) {
            setType('video');
            const video = document.createElement('video');
            video.preload = 'metadata';
            video.onloadedmetadata = () => {
                setMeta({
                    ...newMeta,
                    resolution: `${video.videoWidth}x${video.videoHeight}`,
                    duration: video.duration.toFixed(2) + 's'
                });
            };
            video.src = objectUrl;
        } else {
            setMeta(newMeta);
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        setUploading(true);
        addLog(`Starting upload (${mode})...`);
        try {
            if (mode === 'url') {
                await createAsset({ url, type, remark });
                addLog(`Asset created from URL: ${url}`);
            } else {
                if (!file) return;
                const formData = new FormData();
                formData.append('file', file);
                formData.append('type', type);
                formData.append('remark', remark);
                await uploadAsset(formData);
                addLog(`File uploaded successfully: ${file.name}`);
            }
            onUploadSuccess();
        } catch (e) {
            console.error(e);
            alert("Upload failed");
            addLog(`Upload failed: ${e.message}`, 'error');
        } finally {
            setUploading(false);
        }
    };

    return (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
            <motion.div 
                initial={{ scale: 0.9, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                exit={{ scale: 0.9, opacity: 0 }}
                className="bg-[#121212] border border-white/10 rounded-2xl w-full max-w-md p-6 shadow-2xl"
            >
                <div className="flex justify-between items-center mb-6">
                    <h3 className="text-xl font-bold">{t('添加新素材', 'Add New Asset')}</h3>
                    <button onClick={onClose} className="p-1 hover:bg-white/10 rounded-full"><X size={20} /></button>
                </div>

                <div className="flex gap-2 mb-6 p-1 bg-white/5 rounded-lg">
                    <button 
                        onClick={() => setMode('file')}
                        className={`flex-1 py-2 text-sm font-medium rounded-md transition-all flex justify-center items-center gap-2 ${mode === 'file' ? 'bg-secondary text-white' : 'text-muted-foreground'}`}
                    >
                        <Upload size={16} /> {t('文件上传', 'File Upload')}
                    </button>
                    <button 
                        onClick={() => setMode('url')}
                        className={`flex-1 py-2 text-sm font-medium rounded-md transition-all flex justify-center items-center gap-2 ${mode === 'url' ? 'bg-secondary text-white' : 'text-muted-foreground'}`}
                    >
                        <LinkIcon size={16} /> {t('外部链接', 'External URL')}
                    </button>
                </div>

                <form onSubmit={handleSubmit} className="space-y-4">
                    <div>
                        <label className="block text-sm font-medium mb-2 text-muted-foreground">{t('素材类型', 'Asset Type')}</label>
                        <div className="flex gap-4">
                            <label className="flex items-center gap-2 cursor-pointer">
                                <input type="radio" checked={type === 'image'} onChange={() => setType('image')} className="accent-primary" />
                                <span>{t('图片', 'Image')}</span>
                            </label>
                            <label className="flex items-center gap-2 cursor-pointer">
                                <input type="radio" checked={type === 'video'} onChange={() => setType('video')} className="accent-primary" />
                                <span>{t('视频', 'Video')}</span>
                            </label>
                        </div>
                    </div>

                    {mode === 'url' ? (
                        <div>
                            <label className="block text-sm font-medium mb-2 text-muted-foreground">URL</label>
                            <input 
                                value={url} onChange={e => setUrl(e.target.value)}
                                className="w-full bg-black/40 border border-white/10 rounded-lg p-3 text-sm focus:border-primary outline-none"
                                placeholder="https://..."
                                required
                            />
                        </div>
                    ) : (
                        <div>
                             <label className="block text-sm font-medium mb-2 text-muted-foreground">{t('文件', 'File')}</label>
                             <div className="border-2 border-dashed border-white/10 rounded-xl p-4 text-center hover:border-white/30 transition-colors relative min-h-[160px] flex flex-col items-center justify-center bg-black/20 overflow-hidden group">
                                <input 
                                    type="file" 
                                    accept={type === 'image' ? "image/*" : "video/*"}
                                    onChange={handleFileChange}
                                    className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10"
                                />
                                
                                {file ? (
                                    <div className="w-full flex flex-col items-center gap-2">
                                        {previewUrl && type === 'image' && (
                                            <img src={previewUrl} className="h-32 object-contain rounded-md shadow-lg border border-white/10" alt="Preview" />
                                        )}
                                        {previewUrl && type === 'video' && (
                                            <video src={previewUrl} className="h-32 object-contain rounded-md shadow-lg border border-white/10" controls />
                                        )}
                                        
                                        <div className="text-primary font-medium text-sm truncate max-w-full px-4">{file.name}</div>
                                        
                                        {/* Metadata Badge */}
                                        {meta && (
                                            <div className="flex gap-2 text-[10px] text-muted-foreground bg-black/40 px-2 py-1 rounded-full border border-white/5">
                                                <span>{meta.size}</span>
                                                {meta.resolution && <span className="border-l border-white/10 pl-2">{meta.resolution}</span>}
                                                {meta.duration && <span className="border-l border-white/10 pl-2">{meta.duration}</span>}
                                            </div>
                                        )}
                                        
                                        <div className="text-[10px] text-muted-foreground mt-1 group-hover:text-white transition-colors">{t('点击替换', 'Click to replace')}</div>
                                    </div>
                                ) : (
                                    <>
                                        <Upload className="w-8 h-8 text-muted-foreground mb-2 opacity-50" />
                                        <div className="text-muted-foreground text-sm">
                                            {t('点击或拖拽选择', 'Click or drop to select')} {type === 'image' ? t('图片', 'image') : t('视频', 'video')}
                                        </div>
                                    </>
                                )}
                             </div>
                        </div>
                    )}

                    <div>
                        <label className="block text-sm font-medium mb-2 text-muted-foreground">{t('备注（可选）', 'Remark (Optional)')}</label>
                        <textarea 
                            value={remark} onChange={e => setRemark(e.target.value)}
                            className="w-full bg-black/40 border border-white/10 rounded-lg p-3 text-sm focus:border-primary outline-none resize-none h-20"
                            placeholder={t('添加备注...', 'Add notes...')}
                        />
                    </div>

                    <button 
                        type="submit" 
                        disabled={uploading}
                        className="w-full py-3 bg-primary text-black font-bold rounded-lg hover:bg-primary/90 transition-all disabled:opacity-50 mt-4"
                    >
                        {uploading ? t('处理中...', 'Processing...') : t('添加到素材库', 'Add to Library')}
                    </button>
                </form>
            </motion.div>
        </div>
    );
};

const AssetDetailModal = ({ asset, onClose, onUpdate }) => {
    const uiLang = getUiLang();
    const t = (zh, en) => tUI(uiLang, zh, en);
    const { addLog } = useLog();
    const [remark, setRemark] = useState(asset.remark || '');
    const [isEditing, setIsEditing] = useState(false);
    const [probingMeta, setProbingMeta] = useState(false);
    const [displayAsset, setDisplayAsset] = useState(asset);
    const category = getAssetCategory(displayAsset?.type);
    const typeLabel = String(category || displayAsset?.type || '').toUpperCase();
    const metaMissing = !displayAsset?.meta_info?.resolution
        && !displayAsset?.meta_info?.width
        && !displayAsset?.meta_info?.height;

    useEffect(() => {
        setDisplayAsset(asset);
        setRemark(asset.remark || '');
        setIsEditing(false);
    }, [asset?.id, asset?.remark, asset?.meta_info]);

    useEffect(() => {
        if (!asset?.id || probingMeta) return;
        if (!metaMissing) return;
        let cancelled = false;
        (async () => {
            try {
                setProbingMeta(true);
                const res = await probeAssetMetadata(asset.id);
                if (cancelled) return;
                if (res?.asset) {
                    setDisplayAsset(res.asset);
                    if (res.updated) onUpdate?.(res.asset);
                }
            } catch (e) {
                if (!cancelled) {
                    console.error(e);
                }
            } finally {
                if (!cancelled) setProbingMeta(false);
            }
        })();
        return () => { cancelled = true; };
    }, [asset?.id]);

    const handleProbeMetadata = async () => {
        setProbingMeta(true);
        try {
            const res = await probeAssetMetadata(asset.id);
            if (res?.asset) {
                setDisplayAsset(res.asset);
                onUpdate?.(res.asset);
                addLog(
                    res.updated
                        ? t('元数据已刷新。', 'Metadata refreshed.')
                        : t('元数据已完整，无需更新。', 'Metadata already complete.'),
                    res.updated ? 'success' : 'info'
                );
            }
        } catch (e) {
            console.error(e);
            addLog(t(`元数据刷新失败：${e.message}`, `Metadata refresh failed: ${e.message}`), 'error');
        } finally {
            setProbingMeta(false);
        }
    };

    const handleSave = async () => {
        try {
            await updateAsset(displayAsset.id, { remark });
            setIsEditing(false);
            onUpdate?.();
        } catch (e) {
            console.error(e);
        }
    };

    return (
         <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 backdrop-blur-md p-4" onClick={onClose}>
             <motion.div 
                initial={{ scale: 0.95, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                exit={{ scale: 0.95, opacity: 0 }}
                className="w-full max-w-5xl h-[80vh] flex bg-[#121212] border border-white/10 rounded-2xl overflow-hidden shadow-2xl"
                onClick={e => e.stopPropagation()}
            >
                {/* Preview Area */}
                <div className="flex-1 bg-black/50 flex flex-col min-w-0 min-h-0">
                    <div className="flex-1 flex items-center justify-center p-8 relative min-h-0">
                        {category === 'image' ? (
                            <img src={getFullUrl(displayAsset.url)} alt="preview" className="max-w-full max-h-full object-contain rounded-lg shadow-2xl" />
                        ) : (
                            <video src={getFullUrl(displayAsset.url)} controls className="max-w-full max-h-full object-contain rounded-lg shadow-2xl" />
                        )}
                        <div className="absolute top-4 left-4 p-2 bg-black/60 backdrop-blur rounded-lg text-xs text-white/50 font-mono">
                            {typeLabel}
                        </div>
                    </div>
                    <AssetPreviewMetaBar asset={displayAsset} t={t} loading={probingMeta} />
                </div>

                {/* Sidebar Info */}
                <div className="w-80 bg-card border-l border-white/10 p-6 flex flex-col">
                    <div className="flex justify-between items-start mb-6">
                        <h3 className="font-bold text-lg leading-tight break-all">{displayAsset.filename || t('未命名素材', 'Untitled Asset')}</h3>
                        <button onClick={onClose} className="p-1 hover:bg-white/10 rounded-full ml-2"><X size={20} /></button>
                    </div>

                    <div className="space-y-6 flex-1 overflow-y-auto">
                        <div>
                            <label className="text-xs font-bold text-muted-foreground uppercase mb-2 block">{t('生成时间', 'Generated')}</label>
                            <p className="text-sm font-mono text-white/80">{formatGeneratedAt(displayAsset.created_at) || '-'}</p>
                        </div>
                        
                        <div>
                            <div className="flex justify-between items-center mb-2">
                                <label className="text-xs font-bold text-muted-foreground uppercase block">{t('元数据', 'Metadata')}</label>
                                <button
                                    type="button"
                                    onClick={handleProbeMetadata}
                                    disabled={probingMeta}
                                    className="text-[11px] px-2 py-1 rounded bg-white/5 hover:bg-white/10 text-primary disabled:opacity-50 flex items-center gap-1"
                                >
                                    {probingMeta ? <Loader2 size={12} className="animate-spin" /> : <Info size={12} />}
                                    {probingMeta ? t('读取中...', 'Reading...') : t('刷新元数据', 'Refresh Metadata')}
                                </button>
                            </div>
                            {displayAsset.meta_info && Object.keys(displayAsset.meta_info).length > 0 ? (
                                <div className="bg-black/30 rounded-lg p-3 space-y-1">
                                    {Object.entries(displayAsset.meta_info)
                                        .map(([k, v]) => formatMetadataEntry(k, v, displayAsset.meta_info))
                                        .filter(Boolean)
                                        .map((entry) => (
                                            <div key={entry.key} className="flex justify-between text-xs gap-2">
                                                <span className="text-white/40">{entry.label}:</span>
                                                <span className="font-mono text-white/80 text-right break-all">
                                                    {entry.value || '-'}
                                                    {entry.suffix ? <span className="ml-1 text-white/50">({entry.suffix})</span> : null}
                                                </span>
                                            </div>
                                        ))}
                                </div>
                            ) : (
                                <p className="text-xs text-white/40 italic">{t('暂无元数据，可点击刷新读取。', 'No metadata yet. Click refresh to probe.')}</p>
                            )}
                        </div>

                        <div>
                            <div className="flex justify-between items-center mb-2">
                                <label className="text-xs font-bold text-muted-foreground uppercase block">{t('用途备注', 'Usage Remark')}</label>
                                {!isEditing && (
                                    <button onClick={() => setIsEditing(true)} className="text-primary hover:text-primary/80"><Edit2 size={12} /></button>
                                )}
                            </div>
                            {isEditing ? (
                                <div className="space-y-2">
                                    <textarea 
                                        value={remark} 
                                        onChange={e => setRemark(e.target.value)}
                                        className="w-full bg-black/20 border border-white/10 rounded p-2 text-sm"
                                        rows={4}
                                    />
                                    <div className="flex gap-2 justify-end">
                                        <button onClick={() => setIsEditing(false)} className="text-xs px-2 py-1 bg-secondary rounded">{t('取消', 'Cancel')}</button>
                                        <button onClick={handleSave} className="text-xs px-2 py-1 bg-primary text-black rounded font-bold">{t('保存', 'Save')}</button>
                                    </div>
                                </div>
                            ) : (
                                <p className="text-sm text-white/70 italic bg-white/5 p-3 rounded-lg min-h-[4rem]">
                                    {asset.remark || t('暂无备注。', 'No remarks added.')}
                                </p>
                            )}
                        </div>

                        {category === 'image' && (
                            <div className="pt-6 border-t border-white/10">
                                <label className="text-xs font-bold text-muted-foreground uppercase mb-2 block">{t('AI 修改', 'AI Modify')}</label>
                                <div className="text-[10px] text-white/40 mb-2">{t('将使用原图作为参考，结果会保存为新素材。', 'Original image will be used as reference. Result will be saved as new asset.')}</div>
                                <RefineControl 
                                    originalText="" 
                                    onUpdate={() => {}} 
                                    currentImage={asset.url}
                                    onImageUpdate={async (url) => {
                                        try {
                                             const res = await fetch(url);
                                             const blob = await res.blob();
                                             const fname = (asset.filename || 'asset').replace(/\.[^/.]+$/, "");
                                             const file = new File([blob], `${fname}_refined.png`, { type: 'image/png' });
                                             await uploadAsset(file);
                                             onUpdate();
                                             alert("Refined version saved as new asset!");
                                        } catch(e) { console.error(e); alert(`Failed to save result: ${e?.message || 'Unknown error'}`); }
                                    }}
                                    type="image"
                                />
                            </div>
                        )}
                        
                            {category === 'image' && (
                             <AnalyzeSection asset={asset} />
                        )}
                    </div>
                </div>
            </motion.div>
         </div>
    );
};

const AnalyzeSection = ({ asset }) => {
    const uiLang = getUiLang();
    const t = (zh, en) => tUI(uiLang, zh, en);
    const functionApiConfigs = useFunctionApis();
    const [analyzing, setAnalyzing] = useState(false);
    const [result, setResult] = useState('');

    const handleAnalyze = async () => {
        setAnalyzing(true);
        try {
            const data = await analyzeAssetImage({
                asset_id: asset.id,
                function_name: 'script_analysis',
            });
            setResult(data.result);
        } catch (e) {
            console.error(e);
            setResult(t(`分析失败：${e.message}`, `Analysis Failed: ${e.message}`));
        } finally {
            setAnalyzing(false);
        }
    };

    const copyToClipboard = () => {
        if (!result) return;
        navigator.clipboard.writeText(result);
        alert(t('提示词已复制到剪贴板！', 'Prompt copied to clipboard!')); 
    };

    return (
        <div className="pt-6 border-t border-white/10 mt-6">
            <div className="flex justify-between items-center mb-3">
                <label className="text-xs font-bold text-muted-foreground uppercase block flex items-center gap-2">
                    <Sparkles size={12} className="text-primary" />
                    {t('风格分析', 'Style Analysis')}
                </label>
                {result && (
                    <button onClick={copyToClipboard} className="text-white/60 hover:text-white" title={t('复制', 'Copy')}>
                        <Copy size={12} />
                    </button>
                )}
            </div>

            <div className="mb-3">
                <FunctionApiSelector
                    functionName="script_analysis"
                    configs={functionApiConfigs}
                    label={t('分析模型: ', 'Analysis: ')}
                />
            </div>
            
            {!result && !analyzing && (
                <button 
                    onClick={handleAnalyze}
                    className="w-full py-2 bg-secondary/50 border border-white/10 rounded-lg text-xs font-medium hover:bg-secondary hover:text-white transition-colors flex items-center justify-center gap-2"
                >
                    <Sparkles size={14} />
                    {t('提取风格与提示词', 'Extract Style & Prompt')}
                </button>
            )}

            {analyzing && (
                <div className="flex items-center justify-center py-4 text-xs text-muted-foreground gap-2">
                    <Loader2 size={14} className="animate-spin text-primary" />
                    {t('正在分析图片...', 'Analyzing image...')}
                </div>
            )}

            {result && (
                <div className="relative group">
                    <p className="text-xs leading-relaxed text-white/80 p-3 bg-black/30 border border-white/5 rounded-lg max-h-40 overflow-y-auto font-mono">
                        {result}
                    </p>
                    <button 
                        onClick={() => setResult('')}
                        className="absolute right-2 top-2 p-1 text-white/20 hover:text-red-400 hidden group-hover:block"
                    >
                        <X size={10} />
                    </button>
                </div>
            )}
        </div>
    );
};

export default AssetsLibrary;
