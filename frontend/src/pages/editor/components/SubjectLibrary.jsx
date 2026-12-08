
import FunctionApiSelector from '../../../components/FunctionApiSelector';
import { useFunctionApis } from '../../../components/useFunctionApis';
import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import { MediaPickerModal, AssetHoverMetaOverlay } from './MediaModals';
import AiEntityCreateDialog from './AiEntityCreateDialog';
import { useNavigate, useParams } from 'react-router-dom';
import { useLog } from '../../../context/LogContext';
import ReactMarkdown from 'react-markdown';
import { useStore } from '../../../lib/store';
import LogPanel from '../../../components/LogPanel';
import ProjectStatusBar from '../../../components/ProjectStatusBar';
import { ImagePlus, Briefcase, X, LayoutDashboard, FileText, Clapperboard, Users, Film, Settings as SettingsIcon, Settings2, ArrowLeft, ChevronDown, Plus, Trash2, Upload, Download, Table as TableIcon, Edit3, ScrollText, LayoutList, Copy, Image as ImageIcon, Video, FolderOpen, Maximize2, Info, RefreshCw, Wand2, Box, Eye, Link as LinkIcon, CheckCircle, Check, Languages, Loader2, Save, Layers, ArrowUp, Sparkles, Square, CheckSquare, MoreHorizontal, Crop, Unlink, PanelsTopLeft, AlertTriangle, Paintbrush, Cpu, Timer, History, RotateCcw, Stethoscope } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { API_URL, BASE_URL, ASSET_BASE_URL } from '../../../config';
import { setUiLang as setGlobalUiLang } from '../../../lib/uiLang';

import {
    getFullUrl, createInitialFrameTrimState, clampFrameTrimPercent, normalizeFrameTrimMargins, brokenMediaUrls, brokenSceneImageUrls, warmMediaUrls, shouldBypassBrokenMediaCache, rememberBrokenMediaUrl, clearBrokenMediaUrl, isBrokenMediaUrl, rememberWarmMediaUrl, isWarmMediaUrl, getSafeMediaUrl, extractImageJobResultUrl, rememberBrokenSceneImageUrl, isBrokenSceneImageUrl, normalizeBatchParallelLimit, normalizeAsciiSubjectSeparatorsForDeps, normalizeSubjectNameForDeps, normalizeSubjectKeyForDeps, normalizeAsciiSubjectSeparators, normalizeSubjectName, normalizeSubjectKey, normalizeImportSubjectKey, IMG_PLACEHOLDER_SRC, parseVisualDependencies, SafeImage, SafeAudio, normalizeMediaRefList, areMediaRefListsEqual, collectMatchedEntitiesFromPrompt, collectMatchedEntityImageUrlsFromPrompt, SCENE_SUBJECT_TYPE_LABELS, getSceneSubjectStatusKey, splitSceneSubjectNames, normalizeSceneSubjectDefaultType, parseTypedSceneSubjectToken, extractSceneSubjectRefsFromField, buildSceneSubjectNameCandidates, extractSceneSubjectRefs, findMatchingEntityByType, findMissingSceneSubjectRefs, findCrossTypeEntityMatches, buildSceneSubjectPlaceholderPayload, createMissingSceneSubjectPlaceholders, collectMatchedSubjectImageUrlsFromPrompt, resolveUnifiedVideoMode, buildAutoVideoRefList, resolveShotVideoPosterUrl, LazyHoverVideo, InViewVideo, ManagedVideoPlayer, parseEpisodeNumberFromText, normalizeEpisodeTitleForDisplay, buildEntityImageGenerationPrompts, normalizeImageSizeOption, bumpImageSizeOption, normalizeAspectRatioOption, parseAspectRatioParts, parseAspectRatioValue, reduceAspectRatioParts, buildAspectRatioString, inferImageSizeFromResolution, getEpisodePreferredImageSize, getEpisodePreferredAspectRatio, getProjectPreferredImageSize, getProjectPreferredAspectRatio, buildShotDiptychPlan, getShotDiptychLayoutLabel, buildShotDiptychLayoutInstruction, buildShotDiptychAspectContract, getShotDiptychSeamTrimPx, getShotDiptychSeamBiasPx, getShotDiptychFallbackCropPx, JOINT_DIPTYCH_SPLIT_UPLOAD_VERSION, SHOT_FRAME_ASSET_UPLOAD_VERSION, hashStableText, buildJointShotDiptychUploadIdempotencyKey, buildShotFrameAssetUploadIdempotencyKey, collectSupportedAspectRatioOptions, collectSupportedImageSizeOptions, selectBestShotDiptychRequestAspectRatio, selectBestSupportedImageSize, resolveShotPanelExportResolution, resolveShotDiptychRequestResolution, getResolutionByAspectAndImageSize, SHOT_IMAGE_CFG_MIN, SHOT_IMAGE_CFG_MAX, SHOT_IMAGE_CFG_STEP, SHOT_IMAGE_CFG_FALLBACK, clampShotImageCfg, resolveShotImageCfgDefault, extractDialogueOnlyFromPrompt, inferLanguageCodeFromProjectLanguage, buildVoicePromptWithEntityContext, buildEpisodeDisplayLabel, isEphemeralProviderMediaUrl, entityImageNeedsOssPersist, useTabMediaRefreshEffect, TabMediaRefreshButton, useMediaReloadTick
} from '../editorHelpers';

import { generateEntityFromText, generateEntityFromImage, generateEntityDerived } from '../../../services/api';
import { isReusableMainEnvironmentAsset } from '../reuseEnvAssets';
import {
    DERIVED_GRID_REGEN_NEGATIVE,
    gridCropPixels,
    isEnvironmentEntity,
    isGridCropDerivedEntity,
    isSpecialCutDerivedEntity,
    assetCardIntro,
    isMainEnvironmentEntity,
    omitsProjectStyleInjection,
    stripProjectStyleInjection,
    promptForDerivedGeneration,
    derivedCellReference,
    derivedDependencyImageUrl,
    isStateDerivedEntity,
    mainQuadCellAddresses,
    planDerivedGridCell,
    planDerivedCellReference,
    planDerivedGridRegen,
    resolveDerivedViewAngle,
    resolveGridForAngle,
    assetProxyFetchUrl,
    sameMediaUrl,
    usesCroppedCellReference,
    QUAD_CELL_POSITIONS,
    isCollidingGridCellUrl,
    readQuadCellImages,
    quadSheetImageUrl,
    entityImageMatchesQuadCell,
    mainEnvironmentDisplayImageUrl,
    singleCellEditInstruction,
    mainEnvironmentDesignDescription,
    withMainEnvironmentOpening,
    quadImagePrompt,
    applyQuadProportionLocks,
    applyWhiteModelQuadReference,
    whiteModelReferenceUrl,
    whiteModelLineUrl,
    whiteModelPaintUrl,
    layoutPlateUrl,
    owningLayoutEntity,
    withFreshLayoutPictures,
    consistencyWhiteModel,
    whiteModelFromConsistencyResult,
    withWhiteModelEditInstruction,
    readSavedGridRegenPrompt,
    stripMainEnvironmentDraftWrapper,
    resolveSubmittedGridRegenPrompt,
} from '../derivedGridRegen';
import { 
    fetchProject, 
    updateProject,
    generateProjectStoryGlobal,
    analyzeProjectNovel,
    generateProjectCharacterProfile,
    fetchEpisodes, 
    createEpisode, 
    updateEpisode,
    updateEpisodeSegments,
    deleteEpisode,
    fetchScenes, 
    createScene,
    updateScene, 
    deleteScene,
    regenerateScene,
    fetchShots,
    fetchEpisodeShots,
    createShot,
    updateShot,
    deleteShot,
    fetchEntities, 
    createEntity,
    updateEntity,
    generateEnvironmentLayout,
    ensureEnvironmentLayoutLine,
    adjustEnvironmentCamera,
    deleteEntity,
    deleteAllEntities,
    generateImage,
    submitImageGenerationJob,
    getImageGenerationJobStatus,
    generateVideo,
    generateVoice,
    fetchAssets,
    deleteAsset, 
    generateSceneShots,
    regenerateSceneShots,
    fetchSceneShotsPrompt,
    createAsset,
    uploadAsset,
    getSettings,
    getSystemSettings,
    getPromptSubmitLanguagePreference,
    resolvePromptSubmitLanguage,
    translateText,
    analyzeScene,
    analyzeAssetImage,
    waitForAsyncTask,
    stopAsyncTask,
    fetchPrompt,
    fetchMe,
    fetchShot,
    analyzeEntityImage,
    checkEnvironmentImageConsistency,
    applySceneAIResult,
    updateSceneLatestAIResult,
    getSceneLatestAIResult,
    generateEpisodeCharacterProfile,
    generateEpisodeScenes,
    generateProjectEpisodeScripts,
    getProjectEpisodeScriptsStatus,
    stopProjectEpisodeScripts,
    startSceneAiShotsBatch,
    getSceneAiShotsBatchStatus,
    stopSceneAiShotsBatch,
    startEpisodeScenesGeneration,
    getEpisodeScenesGenerationStatus,
    stopEpisodeScenesGeneration,
    startShotMediaBatch,
    getShotMediaBatchStatus,
    getVideoGenerationJobStatus,
    stopGenerationJob,
    deleteGenerationJob,
    stopAllGenerationJobs,
    stopShotMediaBatch,
    saveProjectStoryGeneratorGlobalInput,
    exportProjectStoryGlobalPackage,
    importProjectStoryGlobalPackage,
    saveProjectCharacterCanonInput,
    saveProjectCharacterCanonCategories,
    updateProjectCharacterProfiles,
    fetchProjectReviewThreads,
    createProjectReviewThread,
    fetchReviewThreadRounds,
    fetchReviewRoundMessages,
    createReviewRoundMessage,
    markReviewThreadRead,
    recordSystemLogAction,
    rebindShotMediaAssets,
    backfillEpisodeMediaFromLibrary,
    persistEntityMedia,
    getCachedUserPreferences,
    probeAssetMetadata,
} from '../../../services/api';

import RefineControl from '../../../components/RefineControl.jsx';
import AssetPreviewMetaBar from '../../../components/AssetPreviewMetaBar';
import VideoStudio from '../../../components/VideoStudio';
import InputGroup from './InputGroup';
import MarkdownCell from './MarkdownCell';
import MarkdownHelpModal from './MarkdownHelpModal';
import AiDiagnosisModal from './AiDiagnosisModal';
import {
    PROVIDER_LABELS,
    MODEL_OPTIONS,
    getSettingSourceByCategory,
    formatProviderModelEndpointError,
} from '../editorConfig';
import {
    PROJECT_EP_TYPE_OPTIONS,
    PROJECT_EP_LANGUAGE_OPTIONS,
    PROJECT_EP_BASE_POSITIONING_OPTIONS,
    PROJECT_EP_GLOBAL_STYLE_OPTIONS,
    PROJECT_EP_TONE_OPTIONS,
    PROJECT_EP_LIGHTING_OPTIONS,
    PROJECT_EP_QUALITY_OPTIONS,
    PROJECT_SCENE_ANALYSIS_ERA_OPTIONS,
    PROJECT_SCENE_ANALYSIS_REGION_OPTIONS,
    PROJECT_SCENE_ANALYSIS_MODEL_FAMILY_OPTIONS,
    PROJECT_SCENE_ANALYSIS_WORKFLOW_OPTIONS,
    PROJECT_SCENE_ANALYSIS_GOAL_OPTIONS,
    PROJECT_SCENE_ANALYSIS_CHARACTER_EMPHASIS_OPTIONS,
    PROJECT_SCENE_ANALYSIS_NARRATIVE_DENSITY_OPTIONS,
    PROJECT_SCENE_ANALYSIS_COMMERCIAL_CONSTRAINT_OPTIONS,
    PROJECT_SCENE_ANALYSIS_MODALITY_OPTIONS,
    PROJECT_SCENE_ANALYSIS_CONTINUITY_OPTIONS,
    PROJECT_SCENE_ANALYSIS_SAFETY_OPTIONS,
    PROJECT_SCENE_ANALYSIS_DEFAULTS,
    normalizeProjectEpisodeType,
    normalizeProjectEpisodeLanguage,
    normalizeProjectEpisodeBasePositioning,
    normalizeProjectEpisodeGlobalStyle,
    normalizeProjectEpisodeTone,
    normalizeProjectEpisodeLighting,
    normalizeProjectEpisodeQuality,
} from '../projectOptionConfig';

// RefineControl moved to components/RefineControl.jsx
import { processPrompt } from '../../../lib/promptUtils';
import { entityNameAppearsInText, entityTokenMatchesName, normalizeEntityToken } from '../../../lib/entityToken';
import {
    buildCurrentBoundPickerRows,
    episodeDisplayNumber,
    episodeNumberFromList,
    episodeSortNumber,
    pickNearestEpisodeSameNameReuseSource,
    resolveDependencyEntity,
} from '../assetDependencyResolve';
import SettingsPage from '../../Settings';
import { confirmUiMessage, promptUiMessage } from '../../../lib/uiMessage';
import { DeletionTrashModal } from '../../../components/DeletionTrashModal';

// Character Canon (Authoritative) generator (shared)

import { CANON_TAG_STORAGE_KEY, CANON_IDENTITY_STORAGE_KEY, PROJECT_SCENE_ANALYSIS_OVERVIEW_FIELDS, DEFAULT_CANON_TAG_CATEGORIES, DEFAULT_CANON_IDENTITY_CATEGORIES, canonOptionValue, normalizeCanonTagCategories, normalizeUserListValues, formatUserListForTextarea, formatManagedUserHint } from '../editorConstants';

const toRenderableText = (value) => {
    if (value === null || value === undefined) return '';
    if (typeof value === 'string') return value.trim();
    if (typeof value === 'number' || typeof value === 'boolean') return String(value);
    try {
        const serialized = JSON.stringify(value);
        return serialized === '{}' || serialized === '[]' ? '' : serialized;
    } catch {
        return '';
    }
};

const dependencyEpisodeNumberOf = (episodes) => (episodeId) => episodeNumberFromList(episodes, episodeId);

const buildEntityNameMap = (entities) => {
    const nameMap = new Map();
    (Array.isArray(entities) ? entities : []).forEach((entity) => {
        const normName = normalizeEntityToken(entity?.name || '');
        const normNameEn = normalizeEntityToken(entity?.name_en || '');
        if (normName) nameMap.set(normName, entity);
        if (normNameEn) nameMap.set(normNameEn, entity);
    });
    return nameMap;
};

const isDirectImageRefToken = (value) => /^(https?:\/\/|\/uploads\/|\/static\/|data:image\/)/i.test(String(value || '').trim());

const parseEntityCustomAttributes = (entity) => {
    const raw = entity?.custom_attributes;
    if (!raw) return {};
    if (typeof raw === 'string') {
        try {
            const parsed = JSON.parse(raw);
            return parsed && typeof parsed === 'object' ? parsed : {};
        } catch {
            return {};
        }
    }
    return typeof raw === 'object' ? raw : {};
};

const uniqueTrimmedUrls = (values) => {
    const urls = [];
    const seen = new Set();
    (Array.isArray(values) ? values : []).forEach((value) => {
        const text = String(value || '').trim();
        if (!text || seen.has(text)) return;
        seen.add(text);
        urls.push(text);
    });
    return urls;
};

const listProjectMatchedSourceImageUrls = (entity, projectInfo) => {
    const rows = Array.isArray(projectInfo?.promo_source_images) ? projectInfo.promo_source_images : [];
    const type = String(entity?.type || '').trim().toLowerCase();
    const names = [entity?.name, entity?.name_en, entity?.base_name_en]
        .map((item) => String(item || '').replace(/\s+/g, '').toLowerCase())
        .filter(Boolean);
    const urls = [];
    rows.forEach((row) => {
        const kind = String(row?.kind || '').trim().toLowerCase();
        if (kind && type && kind !== type) return;
        const aliases = [row?.name, ...(Array.isArray(row?.aliases) ? row.aliases : [])]
            .map((item) => String(item || '').replace(/\s+/g, '').toLowerCase())
            .filter(Boolean);
        if (!aliases.some((alias) => names.includes(alias))) return;
        (Array.isArray(row?.urls) ? row.urls : []).forEach((url) => urls.push(url));
    });
    return uniqueTrimmedUrls(urls);
};

const listEntityBoundSourceImageUrls = (entity) => {
    const attrs = parseEntityCustomAttributes(entity);
    if (attrs.source_images_overridden) {
        return uniqueTrimmedUrls(attrs.source_image_urls);
    }
    if (!Array.isArray(attrs.source_image_urls)) return null;
    return uniqueTrimmedUrls(attrs.source_image_urls);
};

const listMaterialSourceImageUrls = (entity, projectInfo) => {
    const bound = listEntityBoundSourceImageUrls(entity);
    if (bound) return bound;
    return listProjectMatchedSourceImageUrls(entity, projectInfo);
};

const hasMaterialSourceImageContext = (entity, projectInfo) => {
    if (listMaterialSourceImageUrls(entity, projectInfo).length > 0) return true;
    if (Array.isArray(projectInfo?.promo_source_images) && projectInfo.promo_source_images.length > 0) return true;
    if (projectInfo?.source_promo_project_id || projectInfo?.promo_single_scene) return true;
    return Boolean(parseEntityCustomAttributes(entity).promo_source_attached);
};

const collectPromoSourceImageUrls = (entity, projectInfo) => uniqueTrimmedUrls([
    ...listMaterialSourceImageUrls(entity, projectInfo),
    ...parseVisualDependencies(entity?.visual_dependencies).filter(isDirectImageRefToken),
]);

const getEntityVisualDependencyTargets = (entity, allEntities, nameMap = null, episodeNumberOf = null) => {
    const deps = parseVisualDependencies(entity?.visual_dependencies);
    const seen = new Set();
    const targets = [];
    const preferredEpisodeId = entity?.episode_id;
    deps.forEach((depRaw) => {
        if (isDirectImageRefToken(depRaw)) return;
        const dep = normalizeEntityToken(depRaw);
        let target = resolveDependencyEntity(depRaw, allEntities, preferredEpisodeId, episodeNumberOf);
        if (!target) {
            const mapped = nameMap?.get?.(dep) || null;
            const preferred = String(preferredEpisodeId || '').trim();
            const mappedEpisode = String(mapped?.episode_id || '').trim();
            if (mapped && (!preferred || !mappedEpisode || mappedEpisode === preferred)) {
                target = mapped;
            }
        }
        if (!target || seen.has(target.id)) return;
        seen.add(target.id);
        targets.push({ token: depRaw, entity: target });
    });
    return targets;
};

const getMissingVisualDependencyTargets = (entity, allEntities, resolveImageUrl, nameMap = null, episodeNumberOf = null) => {
    return getEntityVisualDependencyTargets(entity, allEntities, nameMap, episodeNumberOf).filter(({ entity: target }) => {
        const imageUrl = typeof resolveImageUrl === 'function'
            ? resolveImageUrl(target)
            : target?.image_url;
        return !String(imageUrl || '').trim();
    });
};

const formatEntityDependencyLabel = (entry) => {
    const target = entry?.entity;
    const token = String(entry?.token || '').trim();
    return target?.name || target?.name_en || token || String(target?.id || '');
};

const topoSortEntitiesByVisualDependencies = (entities, allEntities, nameMap, episodeNumberOf = null) => {
    if (!Array.isArray(entities) || entities.length <= 1) return [...(entities || [])];

    const entityIds = new Set(entities.map((entity) => entity.id));
    const orderIndex = new Map(entities.map((entity, index) => [entity.id, index]));
    const inDegree = new Map(entities.map((entity) => [entity.id, 0]));
    const adj = new Map(entities.map((entity) => [entity.id, []]));

    entities.forEach((entity) => {
        getEntityVisualDependencyTargets(entity, allEntities, nameMap, episodeNumberOf).forEach(({ entity: target }) => {
            if (!entityIds.has(target.id) || target.id === entity.id) return;
            adj.get(target.id).push(entity.id);
            inDegree.set(entity.id, (inDegree.get(entity.id) || 0) + 1);
        });
    });

    const pending = entities
        .filter((entity) => (inDegree.get(entity.id) || 0) === 0)
        .sort((a, b) => orderIndex.get(a.id) - orderIndex.get(b.id));
    const sorted = [];

    while (pending.length > 0) {
        const current = pending.shift();
        sorted.push(current);
        (adj.get(current.id) || []).forEach((dependentId) => {
            const nextDegree = (inDegree.get(dependentId) || 0) - 1;
            inDegree.set(dependentId, nextDegree);
            if (nextDegree === 0) {
                pending.push(entities.find((entity) => entity.id === dependentId));
                pending.sort((a, b) => orderIndex.get(a.id) - orderIndex.get(b.id));
            }
        });
    }

    entities.forEach((entity) => {
        if (!sorted.some((item) => item.id === entity.id)) sorted.push(entity);
    });

    return sorted;
};

const sortEntitiesBySceneThenDependencies = (entities, sceneRankMap, allEntities, nameMap, episodeNumberOf = null) => {
    const getRank = (entity) => (sceneRankMap.has(entity.id) ? sceneRankMap.get(entity.id) : 999999);
    const groups = new Map();

    (entities || []).forEach((entity) => {
        const rank = getRank(entity);
        if (!groups.has(rank)) groups.set(rank, []);
        groups.get(rank).push(entity);
    });

    return Array.from(groups.keys())
        .sort((a, b) => a - b)
        .flatMap((rank) => topoSortEntitiesByVisualDependencies(groups.get(rank) || [], allEntities, nameMap, episodeNumberOf));
};

/** Scene rank → within-scene dependency topo → global dependency topo (stable on prior order). */
const sortEntitiesForBatchGeneration = (entities, sceneRankMap, allEntities, nameMap, episodeNumberOf = null) => {
    const sceneThenLocal = sortEntitiesBySceneThenDependencies(entities, sceneRankMap, allEntities, nameMap, episodeNumberOf);
    return topoSortEntitiesByVisualDependencies(sceneThenLocal, allEntities, nameMap, episodeNumberOf);
};

const downloadMainEnvironmentImage = async (imageUrl) => {
    const stable = String(imageUrl || '').trim();
    if (!stable) throw new Error('main environment image url missing');
    const proxyUrl = assetProxyFetchUrl(stable, API_URL);
    const target = proxyUrl || getFullUrl(stable);
    const headers = {};
    try {
        const token = localStorage.getItem('token');
        if (token && proxyUrl) headers.Authorization = `Bearer ${token}`;
    } catch {
        /* ignore unavailable localStorage */
    }
    let response;
    try {
        response = await fetch(target, { headers });
    } catch (error) {
        const detail = String(error?.message || 'Failed to fetch').trim();
        throw new Error(`主环境四宫格下载失败：${detail}`);
    }
    if (!response.ok) {
        throw new Error(`主环境四宫格下载失败（${response.status}）`);
    }
    const blob = await response.blob();
    if (!blob?.size) throw new Error('主环境四宫格下载失败（空文件）');
    return blob;
};

const decodeImageBlob = (blob) => new Promise((resolve, reject) => {
    const objectUrl = URL.createObjectURL(blob);
    const element = new Image();
    element.onload = () => {
        URL.revokeObjectURL(objectUrl);
        resolve(element);
    };
    element.onerror = () => {
        URL.revokeObjectURL(objectUrl);
        reject(new Error('主环境四宫格图片无法解码'));
    };
    element.src = objectUrl;
});

export const SubjectLibrary = ({ projectId, project, currentEpisode, episodes = [], uiLang = 'zh', userBatchParallelLimit = 3, onImportText = null, tabMediaRefreshSignal = 0, isTabActive = true, onMediaRefreshRequest = null }) => {
    const SUBJECT_BATCH_RUNTIME_STORAGE_KEY = 'aistory.subjectBatchRuntime.v1';
    // Bump to one-shot clear stale local subject/shot job caches (ghost "persisting" loops).
    const IMAGE_JOB_CACHE_PURGE_VERSION = '20260720';
    const IMAGE_JOB_CACHE_PURGE_MARKER_KEY = `aistory.imageJobCachePurge.${IMAGE_JOB_CACHE_PURGE_VERSION}`;
    const SUBJECT_BATCH_RUNTIME_TTL_MS = 1000 * 60 * 60 * 6;
    const SUBJECT_BATCH_RUNTIME_STALE_MS = 1000 * 60 * 5;
    const SUBJECT_BATCH_WATCHDOG_INTERVAL_MS = 1000 * 5;
    const SUBJECT_IMAGE_JOB_OWNER_PAGE = 'subject-library';
    const SUBJECT_IMAGE_JOB_MAX_STATUS_FAILURES = 8;
    const SUBJECT_IMAGE_JOB_MAX_STATUS_FAILURES_PERSISTING = 8;
    const SUBJECT_IMAGE_JOB_STATUS_NOT_FOUND_GRACE_MS = 1000 * 60 * 2;
    const SUBJECT_IMAGE_JOB_PERSIST_WAIT_MS = 1000 * 60 * 4;
    const SUBJECT_IMAGE_JOB_PERSIST_LOG_INTERVAL_MS = 1000 * 15;
    const functionApiConfigs = useFunctionApis();
    const [manualModalOpen, setManualModalOpen] = useState(false);
    const [aiDiagnosisOpen, setAiDiagnosisOpen] = useState(false);
    const [aiDiagnosisWorkspaceSummary, setAiDiagnosisWorkspaceSummary] = useState('');
    const createSubjectBatchTaskState = useCallback(() => ({
        running: false,
        progress: null,
        scopeKey: '',
        updatedAt: 0,
    }), []);

    const normalizeSubjectBatchTask = useCallback((rawTask) => {
        const now = Date.now();
        if (!rawTask || typeof rawTask !== 'object') {
            return createSubjectBatchTaskState();
        }

        const updatedAt = Number(rawTask.updatedAt || 0) || 0;
        if (updatedAt > 0 && (now - updatedAt) > SUBJECT_BATCH_RUNTIME_TTL_MS) {
            return createSubjectBatchTaskState();
        }

        return {
            running: Boolean(rawTask.running),
            progress: rawTask.progress && typeof rawTask.progress === 'object' ? rawTask.progress : null,
            scopeKey: String(rawTask.scopeKey || ''),
            updatedAt,
        };
    }, [createSubjectBatchTaskState]);

    const readSubjectBatchRuntimeStorage = useCallback(() => {
        try {
            const raw = localStorage.getItem(SUBJECT_BATCH_RUNTIME_STORAGE_KEY);
            if (!raw) return null;
            const parsed = JSON.parse(raw);
            if (!parsed || typeof parsed !== 'object') return null;
            return {
                generate: normalizeSubjectBatchTask(parsed.generate),
                analyze: normalizeSubjectBatchTask(parsed.analyze),
                reconstruct: normalizeSubjectBatchTask(parsed.reconstruct),
            };
        } catch {
            return null;
        }
    }, [normalizeSubjectBatchTask]);

    const writeSubjectBatchRuntimeStorage = useCallback((runtime) => {
        try {
            if (!runtime || typeof runtime !== 'object') {
                localStorage.removeItem(SUBJECT_BATCH_RUNTIME_STORAGE_KEY);
                return;
            }

            const payload = {
                generate: normalizeSubjectBatchTask(runtime.generate),
                analyze: normalizeSubjectBatchTask(runtime.analyze),
                reconstruct: normalizeSubjectBatchTask(runtime.reconstruct),
            };

            const hasRunning = Boolean(payload.generate.running || payload.analyze.running || payload.reconstruct.running);
            if (!hasRunning) {
                localStorage.removeItem(SUBJECT_BATCH_RUNTIME_STORAGE_KEY);
                return;
            }

            localStorage.setItem(SUBJECT_BATCH_RUNTIME_STORAGE_KEY, JSON.stringify(payload));
        } catch {
            // ignore storage failures
        }
    }, [normalizeSubjectBatchTask]);

    const persistedRuntime = readSubjectBatchRuntimeStorage();

    if (!window.__AISTORY_SUBJECT_BATCH_RUNTIME__) {
        window.__AISTORY_SUBJECT_BATCH_RUNTIME__ = {
            generate: persistedRuntime?.generate || createSubjectBatchTaskState(),
            analyze: persistedRuntime?.analyze || createSubjectBatchTaskState(),
            reconstruct: persistedRuntime?.reconstruct || createSubjectBatchTaskState(),
            listeners: new Set(),
        };
    }

    const subjectBatchRuntime = window.__AISTORY_SUBJECT_BATCH_RUNTIME__;
    const getSubjectBatchSnapshot = useCallback(() => ({
        generate: { ...subjectBatchRuntime.generate },
        analyze: { ...subjectBatchRuntime.analyze },
        reconstruct: { ...subjectBatchRuntime.reconstruct },
    }), [subjectBatchRuntime]);
    const emitSubjectBatchRuntime = useCallback(() => {
        writeSubjectBatchRuntimeStorage(subjectBatchRuntime);
        const snapshot = getSubjectBatchSnapshot();
        subjectBatchRuntime.listeners.forEach((listener) => {
            try {
                listener(snapshot);
            } catch {
                // ignore listener errors
            }
        });
    }, [getSubjectBatchSnapshot, subjectBatchRuntime, writeSubjectBatchRuntimeStorage]);
    const updateSubjectBatchTask = useCallback((task, patch) => {
        if (!subjectBatchRuntime[task]) return;
        subjectBatchRuntime[task] = {
            ...subjectBatchRuntime[task],
            ...(patch || {}),
            updatedAt: Date.now(),
        };
        emitSubjectBatchRuntime();
    }, [emitSubjectBatchRuntime, subjectBatchRuntime]);
    const subscribeSubjectBatchRuntime = useCallback((listener) => {
        subjectBatchRuntime.listeners.add(listener);
        return () => {
            subjectBatchRuntime.listeners.delete(listener);
        };
    }, [subjectBatchRuntime]);

    const { addLog: onLog, logs: systemPanelLogs } = useLog();
    const t = useCallback((zh, en) => (uiLang === 'zh' ? zh : en), [uiLang]);
    const openAssetRefPreview = useCallback((url, name) => {
        const stable = String(url || '').trim();
        if (!stable) return;
        setAssetRefPreview({ url: stable, name: String(name || '').trim() });
    }, []);
    const selectedScriptAnalysisApiId = useMemo(() => {
        return Number(localStorage.getItem('func_api_script_analysis') || 0) || null;
    }, [functionApiConfigs?.script_analysis, aiDiagnosisOpen]);

    const subjectBatchScopeKey = String(projectId || '');
    const SUBJECT_BATCH_PARALLEL_LIMIT = userBatchParallelLimit;
    const isMountedRef = useRef(false);
    const [subTab, setSubTab] = useState('character');
    const [createMode, setCreateMode] = useState('manual');
    const [entityListLoading, setEntityListLoading] = useState(false);
    const [isBackfillingEpisodeMedia, setIsBackfillingEpisodeMedia] = useState(false);
    const [trashModalOpen, setTrashModalOpen] = useState(false);
    const [entities, setEntities] = useState([]);
    const [allEntities, setAllEntities] = useState([]); // Store ALL entities for cross-reference
    const [entityEpisodeScope, setEntityEpisodeScope] = useState(() => (currentEpisode?.id ? 'current' : 'all'));
    const [selectedEntity, setSelectedEntity] = useState(null);
    const [showImageModal, setShowImageModal] = useState(false);
    const [imageModalTab, setImageModalTab] = useState('library'); // library, upload, generate
    const [generating, setGenerating] = useState(false);
    const [layoutBusyId, setLayoutBusyId] = useState('');
    const [cameraAdjustBusy, setCameraAdjustBusy] = useState(false);
    const layoutRunRef = useRef(null);
    const freshLayoutRef = useRef({});
    const [environmentConsistency, setEnvironmentConsistency] = useState({ entityId: '', running: false, text: '', tone: '' });
    const [consistencyNotes, setConsistencyNotes] = useState({});
    const [uploadState, setUploadState] = useState('idle'); // idle, uploading, analyzing, completed
    const [assetReuseBusy, setAssetReuseBusy] = useState(false);
    const [isAutoReusingAssets, setIsAutoReusingAssets] = useState(false);
    const [prompt, setPrompt] = useState('');
    const [promptDrafts, setPromptDrafts] = useState({ cn: '', en: '' });
    const [promptSubmitLangPref, setPromptSubmitLangPref] = useState(() => getPromptSubmitLanguagePreference());
    const [tempPromptSubmitLang, setTempPromptSubmitLang] = useState('');
    const [showPromptLangMenu, setShowPromptLangMenu] = useState(false);
    const [refImage, setRefImage] = useState(null);
    const [assetRefPreview, setAssetRefPreview] = useState(null);
    useEffect(() => {
        if (!assetRefPreview?.url) return undefined;
        const onKey = (event) => {
            if (event.key === 'Escape') setAssetRefPreview(null);
        };
        window.addEventListener('keydown', onKey);
        return () => window.removeEventListener('keydown', onKey);
    }, [assetRefPreview]);
    const [inheritAppearance, setInheritAppearance] = useState(true);
    const [whiteModelAsReference, setWhiteModelAsReference] = useState(true);
    const [derivedImageGenMode, setDerivedImageGenMode] = useState('crop');
    const [gridRegenPreparing, setGridRegenPreparing] = useState(false);
    const [gridRegenPromptDrafts, setGridRegenPromptDrafts] = useState({});
    const [gridRegenPromptSaving, setGridRegenPromptSaving] = useState(false);
    const gridRegenPromptDirtyRef = useRef({});
    const gridRegenSaveFlightRef = useRef({});
    const derivedGridRegenPlan = useMemo(() => {
        if (!isGridCropDerivedEntity(selectedEntity)) return null;
        return planDerivedGridRegen(selectedEntity, allEntities);
    }, [selectedEntity, allEntities]);
    useEffect(() => {
        setDerivedImageGenMode('crop');
    }, [selectedEntity?.id]);
    /** Dependency tokens excluded from this generation's asset-reference refs (session-only). */
    const [excludedVisualDepKeys, setExcludedVisualDepKeys] = useState([]);
    const [isUploadingRef, setIsUploadingRef] = useState(false);
    const [refSelectionMode, setRefSelectionMode] = useState(null); // 'assets'
    const [assets, setAssets] = useState([]);
    const [assetsLoading, setAssetsLoading] = useState(false);
    const [assetKeyword, setAssetKeyword] = useState('');
    const [assetEpisodeFilter, setAssetEpisodeFilter] = useState('all');
    const [assetProjectFilter, setAssetProjectFilter] = useState('all');
    const [assetImageTypeFilter, setAssetImageTypeFilter] = useState('all');
    const [assetNameFilter, setAssetNameFilter] = useState('');
    const [includeHistoricalEpisodeAssets, setIncludeHistoricalEpisodeAssets] = useState(false);
    const [imageSelectAction, setImageSelectAction] = useState('direct_use');
    const [viewingEntity, setViewingEntity] = useState(null);
    const viewingGridRegenPlan = useMemo(() => {
        if (!isGridCropDerivedEntity(viewingEntity)) return null;
        return planDerivedGridRegen(viewingEntity, allEntities);
    }, [viewingEntity, allEntities]);
    useEffect(() => {
        setDerivedImageGenMode('crop');
    }, [viewingEntity?.id]);
    useEffect(() => {
        const syncDraft = (entity, plan) => {
            const entityId = String(entity?.id || '').trim();
            if (!entityId || !plan?.ok) return;
            if (gridRegenPromptDirtyRef.current[entityId]) return;
            const next = readSavedGridRegenPrompt(entity) || String(plan.regenPrompt || '');
            setGridRegenPromptDrafts((prev) => (prev[entityId] === next ? prev : { ...prev, [entityId]: next }));
        };
        syncDraft(selectedEntity, derivedGridRegenPlan);
        syncDraft(viewingEntity, viewingGridRegenPlan);
    }, [selectedEntity, derivedGridRegenPlan, viewingEntity, viewingGridRegenPlan]);
    const [entityDetailLinkedAsset, setEntityDetailLinkedAsset] = useState(null);
    const [entityMetaProbing, setEntityMetaProbing] = useState(false);
    const [historyList, setHistoryList] = useState([]);
    const [historyLoading, setHistoryLoading] = useState(false);
    const [showHistoryModal, setShowHistoryModal] = useState(false);

    const handleLoadHistory = async (entityId) => {
        try {
            setHistoryLoading(true);
            setShowHistoryModal(true);
            setHistoryList([]);
            const url = `${API_URL}/entities/${entityId}/history`;
            const header = { headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` } };
            const f_resp = await fetch(url, header);
            if (!f_resp.ok) throw new Error(`HTTP error! status: ${f_resp.status}`);
            const resp = await f_resp.json();
            setHistoryList(Array.isArray(resp) ? resp : []);
        } catch (e) {
            console.error('Failed to load history', e);
            onLog?.('Failed to load history', 'error');
        } finally {
            setHistoryLoading(false);
        }
    };

    const handleRestoreHistory = async (historyId) => {
        if (!confirm(t('确定要恢复到此历史版本吗？', 'Are you sure you want to restore this history version?'))) return;
        try {
            const url = `${API_URL}/entities/history/${historyId}/restore`;
            const header = { method: 'POST', headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}` } };
            const resp = await fetch(url, header);
            if(resp.ok) {
                onLog?.('Restored history successfully', 'success');
                setShowHistoryModal(false);
                fetchEntities();
            } else {
                onLog?.('Failed to restore history', 'error');
            }
        } catch(e) {
            onLog?.(`Error restoring history: ${e}`, 'error');
        }
    };

    const handleSyncFromOld = async (oldId, newId) => {
        if (!confirm(t('将把源实体的当前状态覆盖到此实体，确定吗？', 'Warning: This will overwrite this entity with the source entity state. Continue?'))) return;
        try {
            const url = `${API_URL}/entities/sync`;
            const header = { 
                method: 'POST', 
                headers: { 'Authorization': `Bearer ${localStorage.getItem('token')}`, 'Content-Type': 'application/json' },
                body: JSON.stringify({ source_entity_id: oldId, target_entity_id: newId })
            };
            const resp = await fetch(url, header);
            if(resp.ok) {
                onLog?.('Sync completed successfully', 'success');
                fetchEntities();
            } else {
                onLog?.('Sync failed', 'error');
            }
        } catch(e) {
            onLog?.(`Error syncing: ${e}`, 'error');
        }
    };

    const [viewingEntityTab, setViewingEntityTab] = useState('generate');
    const [quadSplitEntityId, setQuadSplitEntityId] = useState('');
    const [entityMediaRefTab, setEntityMediaRefTab] = useState('video');
    const [entityMediaRefUploading, setEntityMediaRefUploading] = useState(false);
    const [materialSourceBusy, setMaterialSourceBusy] = useState(false);
    const materialSourceFileInputRef = useRef(null);
    const materialSourceActionRef = useRef(null);
    const [entityRefAudioPrompt, setEntityRefAudioPrompt] = useState('');
    const [isGeneratingEntityRefAudio, setIsGeneratingEntityRefAudio] = useState(false);
    const [entityRefAudioPromptByEntity, setEntityRefAudioPromptByEntity] = useState({});
    const [entityRefAudioProfileByEntity, setEntityRefAudioProfileByEntity] = useState({});
    const [entityRefAudioIdentity, setEntityRefAudioIdentity] = useState('');
    const [entityRefAudioTone, setEntityRefAudioTone] = useState('');
    const [entityRefAudioPace, setEntityRefAudioPace] = useState('');
    const [entityRefAudioEmotion, setEntityRefAudioEmotion] = useState('');
    const [entityRefAudioFunctionByTab, setEntityRefAudioFunctionByTab] = useState({
        video: 'generate_entity_reference_audio_video',
        audio: 'generate_entity_reference_audio_audio',
    });
    const [entityRefAudioGenMode, setEntityRefAudioGenMode] = useState('suno');
    const [entityRefAudioSunoByEntity, setEntityRefAudioSunoByEntity] = useState({});
    const [entityRefAudioSunoModel, setEntityRefAudioSunoModel] = useState('V4');
    const [entityRefAudioSunoStyle, setEntityRefAudioSunoStyle] = useState('Classical');
    const [entityRefAudioSunoTitle, setEntityRefAudioSunoTitle] = useState('');
    const [entityRefAudioSunoInstrumental, setEntityRefAudioSunoInstrumental] = useState(true);
    const [entityRefAudioSunoCustomMode, setEntityRefAudioSunoCustomMode] = useState(true);
    const [entityRefAudioSunoNegativeTags, setEntityRefAudioSunoNegativeTags] = useState('');
    const [entityRefAudioSunoVocalGender, setEntityRefAudioSunoVocalGender] = useState('m');
    const [entityRefAudioSunoStyleWeight, setEntityRefAudioSunoStyleWeight] = useState(0.65);
    const [entityRefAudioSunoWeirdness, setEntityRefAudioSunoWeirdness] = useState(0.65);
    const [entityRefAudioSunoAudioWeight, setEntityRefAudioSunoAudioWeight] = useState(0.65);
    const [entityRefAudioSunoPersonaId, setEntityRefAudioSunoPersonaId] = useState('');
    const [entityRefAudioSunoPersonaModel, setEntityRefAudioSunoPersonaModel] = useState('');
    const [advancedInstruction, setAdvancedInstruction] = useState('');

    const ENTITY_REF_AUDIO_TONE_OPTIONS = useMemo(() => ([
        { value: '中高音（清晰明亮）', label: t('中高音（清晰明亮）', 'Mid-high (clear and bright)') },
        { value: '中音（自然平衡）', label: t('中音（自然平衡）', 'Mid (natural and balanced)') },
        { value: '中低音（沉稳克制）', label: t('中低音（沉稳克制）', 'Mid-low (calm and restrained)') },
    ]), [t]);

    const ENTITY_REF_AUDIO_PACE_OPTIONS = useMemo(() => ([
        { value: '慢速（0.85x）', label: t('慢速（0.85x）', 'Slow (0.85x)') },
        { value: '中速偏慢（0.9x）', label: t('中速偏慢（0.9x）', 'Medium-slow (0.9x)') },
        { value: '中速（1.0x）', label: t('中速（1.0x）', 'Medium (1.0x)') },
    ]), [t]);

    const ENTITY_REF_AUDIO_EMOTION_OPTIONS = useMemo(() => ([
        { value: '克制、安抚、轻微紧张', label: t('克制、安抚、轻微紧张', 'Restrained, reassuring, slightly tense') },
        { value: '温柔、坚定、可信赖', label: t('温柔、坚定、可信赖', 'Warm, steady, trustworthy') },
        { value: '冷静、果断、低压感', label: t('冷静、果断、低压感', 'Calm, decisive, low-pressure') },
    ]), [t]);

    const resolveDefaultEntityRefAudioProfile = useCallback((entity) => {
        const normalizedGender = String(entity?.gender || '').trim().toLowerCase();
        const isMale = ['male', 'man', 'boy', 'masculine', 'm', '男', '男性'].some((token) => normalizedGender.includes(token));
        const identityRaw = String(entity?.role || entity?.archetype || entity?.type || '').trim();
        return {
            identity: identityRaw || (isMale ? '守夜人' : '巡夜人'),
            tone: isMale ? '中低音（沉稳克制）' : '中高音（清晰明亮）',
            pace: '中速偏慢（0.9x）',
            emotion: '克制、安抚、轻微紧张',
        };
    }, []);

    const buildDefaultEntityRefAudioPrompt = useCallback((entity, profileOverrides = null) => {
        const normalizedGender = String(entity?.gender || '').trim().toLowerCase();
        const isMale = ['male', 'man', 'boy', 'masculine', 'm', '男', '男性'].some((token) => normalizedGender.includes(token));
        const genderCn = isMale ? '男' : '女';
        const genderEn = isMale ? 'male' : 'female';

        const defaultProfile = resolveDefaultEntityRefAudioProfile(entity);
        const activeProfile = {
            identity: String(profileOverrides?.identity || '').trim() || defaultProfile.identity,
            tone: String(profileOverrides?.tone || '').trim() || defaultProfile.tone,
            pace: String(profileOverrides?.pace || '').trim() || defaultProfile.pace,
            emotion: String(profileOverrides?.emotion || '').trim() || defaultProfile.emotion,
        };

        const ageRaw = String(entity?.age || entity?.age_group || entity?.ageRange || '').trim();
        const ageCn = ageRaw || (isMale ? '28岁' : '25岁');
        const ageEn = ageRaw || (isMale ? '28 years old' : '25 years old');

        const identityCn = activeProfile.identity;
        const identityEn = activeProfile.identity;

        const pitchCn = activeProfile.tone;
        const pitchEn = activeProfile.tone;
        const paceCn = activeProfile.pace;
        const paceEn = activeProfile.pace;
        const emotionCn = activeProfile.emotion;
        const emotionEn = activeProfile.emotion;
        const sampleTextCn = isMale
            ? '夜色渐深，他把门向里关上，压低声音说：“别怕，我在这里。”'
            : '夜色渐深，她把门向里关上，压低声音说：“别怕，我在这里。”';
        const sampleTextEn = isMale
            ? 'As night falls, he closes the door inward and says in a low voice: "Do not be afraid, I am here."'
            : 'As night falls, she closes the door inward and says in a low voice: "Do not be afraid, I am here."';

        return t(
            `【配音设定】\n- 性别：${genderCn}\n- 年龄：${ageCn}\n- 身份：${identityCn}\n- 音调：${pitchCn}\n- 语速：中速偏慢（约0.9x）\n- 情绪：克制、安抚、带轻微紧张\n- 断句与重音：在“别怕”和“我在这里”前各停顿0.2秒并轻微重读\n- 发音：咬字清晰，口气自然，不夸张\n\n【示例台词】\n${sampleTextCn}`,
            `【配音设定】\n- 性别：${genderCn}\n- 年龄：${ageCn}\n- 身份：${identityCn}\n- 音调：${pitchCn}\n- 语速：${paceCn}\n- 情绪：${emotionCn}\n- 断句与重音：在“别怕”和“我在这里”前各停顿0.2秒并轻微重读\n- 发音：咬字清晰，口气自然，不夸张\n\n【示例台词】\n${sampleTextCn}`,
            `[Voice Direction]\n- Gender: ${genderEn}\n- Age: ${ageEn}\n- Identity: ${identityEn}\n- Pitch: ${pitchEn}\n- Pace: ${paceEn}\n- Emotion: ${emotionEn}\n- Pauses and emphasis: pause 0.2s before "Do not be afraid" and "I am here", with gentle emphasis\n- Pronunciation: clear articulation, natural delivery, no exaggeration\n\n[Sample Line]\n${sampleTextEn}`
        );
    }, [resolveDefaultEntityRefAudioProfile, t]);

    const ENTITY_REF_AUDIO_FUNCTION_OPTIONS = useMemo(() => ([
        { value: 'generate_entity_reference_audio_video', label: t('视频页路由', 'Video-tab Route') },
        { value: 'generate_entity_reference_audio_audio', label: t('音频页路由', 'Audio-tab Route') },
        { value: 'generate_entity_reference_audio', label: t('兼容路由', 'Legacy Route') },
    ]), [t]);

    const ENTITY_REF_AUDIO_GEN_MODE_OPTIONS = useMemo(() => ([
        { value: 'suno', label: t('Suno 音乐生成 (KIE)', 'Suno Music (KIE)') },
        { value: 'tts', label: t('配音/TTS', 'Voice / TTS') },
    ]), [t]);

    const ENTITY_REF_AUDIO_SUNO_MODEL_OPTIONS = useMemo(() => ([
        { value: 'V4', label: 'V4' },
        { value: 'V4_5', label: 'V4.5' },
        { value: 'V5', label: 'V5' },
    ]), []);

    const ENTITY_REF_AUDIO_SUNO_STYLE_OPTIONS = useMemo(() => (
        ['Classical', 'Pop', 'Jazz', 'Rock', 'Electronic', 'Ambient', 'Cinematic', 'Folk', 'R&B', 'Hip Hop']
            .map((style) => ({ value: style, label: style }))
    ), []);

    const defaultEntityRefAudioSunoSettings = useCallback((entity) => ({
        customMode: true,
        instrumental: true,
        suno_model: 'V4',
        suno_style: 'Classical',
        suno_title: String(entity?.name || '').trim() ? `${String(entity.name).trim()} Reference Theme` : 'Entity Reference Theme',
        negativeTags: 'Heavy Metal, Upbeat Drums',
        vocalGender: 'm',
        styleWeight: 0.65,
        weirdnessConstraint: 0.65,
        audioWeight: 0.65,
        personaId: '',
        personaModel: '',
    }), []);

    const buildDefaultEntityRefAudioSunoPrompt = useCallback((entity, profileOverrides = null, sunoOverrides = null) => {
        const defaultProfile = resolveDefaultEntityRefAudioProfile(entity);
        const activeProfile = {
            identity: String(profileOverrides?.identity || '').trim() || defaultProfile.identity,
            tone: String(profileOverrides?.tone || '').trim() || defaultProfile.tone,
            pace: String(profileOverrides?.pace || '').trim() || defaultProfile.pace,
            emotion: String(profileOverrides?.emotion || '').trim() || defaultProfile.emotion,
        };
        const entityName = String(entity?.name || activeProfile.identity || 'Character').trim();
        const roleText = String(entity?.role || entity?.archetype || activeProfile.identity || '').trim();
        const styleText = String(sunoOverrides?.suno_style || 'Classical').trim() || 'Classical';
        const emotionText = activeProfile.emotion;
        return t(
            `为角色「${entityName}」生成参考音频：${styleText}风格，情绪基调为${emotionText}，适合${roleText || '该角色'}的人物气质与叙事场景。节奏${activeProfile.pace}，整体${activeProfile.tone}，可用于视频参考与角色声线/氛围锚点。`,
            `Generate reference audio for character "${entityName}": ${styleText} style with emotional tone "${emotionText}", suited to ${roleText || 'this character'} and narrative scenes. Pace: ${activeProfile.pace}. Overall timbre: ${activeProfile.tone}. Suitable as video reference and character mood anchor.`
        );
    }, [resolveDefaultEntityRefAudioProfile, t]);

    const entityRefAudioPromptStorageKey = useMemo(() => {
        const pid = String(projectId || '').trim();
        return pid ? `aistory.entityRefAudioPromptByEntity.${pid}` : 'aistory.entityRefAudioPromptByEntity.global';
    }, [projectId]);

    const entityRefAudioFunctionStorageKey = useMemo(() => {
        const pid = String(projectId || '').trim();
        return pid ? `aistory.entityRefAudioFunctionByTab.${pid}` : 'aistory.entityRefAudioFunctionByTab.global';
    }, [projectId]);

    const entityRefAudioProfileStorageKey = useMemo(() => {
        const pid = String(projectId || '').trim();
        return pid ? `aistory.entityRefAudioProfileByEntity.${pid}` : 'aistory.entityRefAudioProfileByEntity.global';
    }, [projectId]);

    const entityRefAudioSunoStorageKey = useMemo(() => {
        const pid = String(projectId || '').trim();
        return pid ? `aistory.entityRefAudioSunoByEntity.${pid}` : 'aistory.entityRefAudioSunoByEntity.global';
    }, [projectId]);

    const entityRefAudioGenModeStorageKey = useMemo(() => {
        const pid = String(projectId || '').trim();
        return pid ? `aistory.entityRefAudioGenMode.${pid}` : 'aistory.entityRefAudioGenMode.global';
    }, [projectId]);

    useEffect(() => {
        setExcludedVisualDepKeys([]);
    }, [viewingEntity?.id, selectedEntity?.id]);

    const getVisualDepKey = useCallback((dep) => String(dep ?? '').trim(), []);

    const isVisualDepExcluded = useCallback((dep) => {
        const key = getVisualDepKey(dep);
        return Boolean(key) && excludedVisualDepKeys.includes(key);
    }, [excludedVisualDepKeys, getVisualDepKey]);

    const toggleVisualDepExcluded = useCallback((dep, depEntity = null) => {
        const key = getVisualDepKey(dep);
        if (!key) return;
        const currentlyExcluded = excludedVisualDepKeys.includes(key);
        const willExclude = !currentlyExcluded;
        setExcludedVisualDepKeys((prev) => (
            currentlyExcluded ? prev.filter((item) => item !== key) : [...prev, key]
        ));
        if (willExclude) {
            const entityId = depEntity?.id ?? resolveDependencyEntity(
                dep,
                allEntities,
                viewingEntity?.episode_id || selectedEntity?.episode_id || currentEpisode?.id,
                dependencyEpisodeNumberOf(episodes)
            )?.id;
            if (entityId && refImage?.entity_id && String(refImage.entity_id) === String(entityId)) {
                setRefImage(null);
            }
        }
    }, [allEntities, currentEpisode?.id, episodes, excludedVisualDepKeys, getVisualDepKey, refImage?.entity_id, selectedEntity?.episode_id, viewingEntity?.episode_id]);

    useEffect(() => {
        try {
            const raw = localStorage.getItem(entityRefAudioPromptStorageKey);
            if (!raw) return;
            const parsed = JSON.parse(raw);
            if (parsed && typeof parsed === 'object') {
                setEntityRefAudioPromptByEntity(parsed);
            }
        } catch {}
    }, [entityRefAudioPromptStorageKey]);

    useEffect(() => {
        try {
            const cleaned = Object.fromEntries(
                Object.entries(entityRefAudioPromptByEntity || {}).filter(([k, v]) => String(k || '').trim() && String(v || '').trim())
            );
            if (Object.keys(cleaned).length === 0) {
                localStorage.removeItem(entityRefAudioPromptStorageKey);
            } else {
                localStorage.setItem(entityRefAudioPromptStorageKey, JSON.stringify(cleaned));
            }
        } catch {}
    }, [entityRefAudioPromptByEntity, entityRefAudioPromptStorageKey]);

    useEffect(() => {
        try {
            const raw = localStorage.getItem(entityRefAudioProfileStorageKey);
            if (!raw) return;
            const parsed = JSON.parse(raw);
            if (parsed && typeof parsed === 'object') {
                setEntityRefAudioProfileByEntity(parsed);
            }
        } catch {}
    }, [entityRefAudioProfileStorageKey]);

    useEffect(() => {
        try {
            const cleaned = Object.fromEntries(
                Object.entries(entityRefAudioProfileByEntity || {}).filter(([k, v]) => String(k || '').trim() && v && typeof v === 'object')
            );
            if (Object.keys(cleaned).length === 0) {
                localStorage.removeItem(entityRefAudioProfileStorageKey);
            } else {
                localStorage.setItem(entityRefAudioProfileStorageKey, JSON.stringify(cleaned));
            }
        } catch {}
    }, [entityRefAudioProfileByEntity, entityRefAudioProfileStorageKey]);

    useEffect(() => {
        try {
            const raw = localStorage.getItem(entityRefAudioFunctionStorageKey);
            if (!raw) return;
            const parsed = JSON.parse(raw);
            if (parsed && typeof parsed === 'object') {
                setEntityRefAudioFunctionByTab((prev) => ({
                    ...prev,
                    ...(String(parsed.video || '').trim() ? { video: String(parsed.video).trim() } : {}),
                    ...(String(parsed.audio || '').trim() ? { audio: String(parsed.audio).trim() } : {}),
                }));
            }
        } catch {}
    }, [entityRefAudioFunctionStorageKey]);

    useEffect(() => {
        try {
            localStorage.setItem(entityRefAudioFunctionStorageKey, JSON.stringify({
                video: String(entityRefAudioFunctionByTab?.video || 'generate_entity_reference_audio_video').trim(),
                audio: String(entityRefAudioFunctionByTab?.audio || 'generate_entity_reference_audio_audio').trim(),
            }));
        } catch {}
    }, [entityRefAudioFunctionByTab, entityRefAudioFunctionStorageKey]);

    useEffect(() => {
        try {
            const raw = localStorage.getItem(entityRefAudioSunoStorageKey);
            if (!raw) return;
            const parsed = JSON.parse(raw);
            if (parsed && typeof parsed === 'object') {
                setEntityRefAudioSunoByEntity(parsed);
            }
        } catch {}
    }, [entityRefAudioSunoStorageKey]);

    useEffect(() => {
        try {
            const cleaned = Object.fromEntries(
                Object.entries(entityRefAudioSunoByEntity || {}).filter(([k, v]) => String(k || '').trim() && v && typeof v === 'object')
            );
            if (Object.keys(cleaned).length === 0) {
                localStorage.removeItem(entityRefAudioSunoStorageKey);
            } else {
                localStorage.setItem(entityRefAudioSunoStorageKey, JSON.stringify(cleaned));
            }
        } catch {}
    }, [entityRefAudioSunoByEntity, entityRefAudioSunoStorageKey]);

    useEffect(() => {
        try {
            const raw = localStorage.getItem(entityRefAudioGenModeStorageKey);
            const nextMode = String(raw || '').trim();
            if (nextMode === 'suno' || nextMode === 'tts') {
                setEntityRefAudioGenMode(nextMode);
            }
        } catch {}
    }, [entityRefAudioGenModeStorageKey]);

    useEffect(() => {
        try {
            localStorage.setItem(entityRefAudioGenModeStorageKey, entityRefAudioGenMode);
        } catch {}
    }, [entityRefAudioGenMode, entityRefAudioGenModeStorageKey]);

    useEffect(() => {
        const currentEntityKey = String(viewingEntity?.id || '').trim();
        if (!currentEntityKey) {
            setEntityRefAudioPrompt('');
            setEntityRefAudioIdentity('');
            setEntityRefAudioTone('');
            setEntityRefAudioPace('');
            setEntityRefAudioEmotion('');
            setEntityRefAudioSunoModel('V4');
            setEntityRefAudioSunoStyle('Classical');
            setEntityRefAudioSunoTitle('');
            setEntityRefAudioSunoInstrumental(true);
            setEntityRefAudioSunoCustomMode(true);
            setEntityRefAudioSunoNegativeTags('');
            setEntityRefAudioSunoVocalGender('m');
            setEntityRefAudioSunoStyleWeight(0.65);
            setEntityRefAudioSunoWeirdness(0.65);
            setEntityRefAudioSunoAudioWeight(0.65);
            setEntityRefAudioSunoPersonaId('');
            setEntityRefAudioSunoPersonaModel('');
            return;
        }
        const defaultProfile = resolveDefaultEntityRefAudioProfile(viewingEntity);
        const savedProfile = entityRefAudioProfileByEntity?.[currentEntityKey] || {};
        const activeProfile = {
            identity: String(savedProfile?.identity || '').trim() || defaultProfile.identity,
            tone: String(savedProfile?.tone || '').trim() || defaultProfile.tone,
            pace: String(savedProfile?.pace || '').trim() || defaultProfile.pace,
            emotion: String(savedProfile?.emotion || '').trim() || defaultProfile.emotion,
        };
        setEntityRefAudioIdentity(activeProfile.identity);
        setEntityRefAudioTone(activeProfile.tone);
        setEntityRefAudioPace(activeProfile.pace);
        setEntityRefAudioEmotion(activeProfile.emotion);

        const defaultSuno = defaultEntityRefAudioSunoSettings(viewingEntity);
        const savedSuno = entityRefAudioSunoByEntity?.[currentEntityKey] || {};
        const activeSuno = {
            ...defaultSuno,
            ...savedSuno,
        };
        setEntityRefAudioSunoModel(String(activeSuno.suno_model || 'V4'));
        setEntityRefAudioSunoStyle(String(activeSuno.suno_style || 'Classical'));
        setEntityRefAudioSunoTitle(String(activeSuno.suno_title || defaultSuno.suno_title || ''));
        setEntityRefAudioSunoInstrumental(activeSuno.instrumental !== false);
        setEntityRefAudioSunoCustomMode(activeSuno.customMode !== false);
        setEntityRefAudioSunoNegativeTags(String(activeSuno.negativeTags || defaultSuno.negativeTags || ''));
        setEntityRefAudioSunoVocalGender(String(activeSuno.vocalGender || 'm'));
        setEntityRefAudioSunoStyleWeight(Number(activeSuno.styleWeight ?? 0.65));
        setEntityRefAudioSunoWeirdness(Number(activeSuno.weirdnessConstraint ?? 0.65));
        setEntityRefAudioSunoAudioWeight(Number(activeSuno.audioWeight ?? 0.65));
        setEntityRefAudioSunoPersonaId(String(activeSuno.personaId || ''));
        setEntityRefAudioSunoPersonaModel(String(activeSuno.personaModel || ''));

        const saved = String(entityRefAudioPromptByEntity?.[currentEntityKey] || '').trim();
        if (saved) {
            setEntityRefAudioPrompt(saved);
            return;
        }
        if (entityRefAudioGenMode === 'suno') {
            setEntityRefAudioPrompt(buildDefaultEntityRefAudioSunoPrompt(viewingEntity, activeProfile, activeSuno));
        } else {
            setEntityRefAudioPrompt(buildDefaultEntityRefAudioPrompt(viewingEntity, activeProfile));
        }
    }, [buildDefaultEntityRefAudioPrompt, buildDefaultEntityRefAudioSunoPrompt, defaultEntityRefAudioSunoSettings, entityRefAudioGenMode, entityRefAudioProfileByEntity, entityRefAudioPromptByEntity, entityRefAudioSunoByEntity, resolveDefaultEntityRefAudioProfile, viewingEntity]);
    
    // Analyzing state mapping (entityId -> timestamp)
    const subjectAnalyzingStorageKey = useMemo(() => {
        const pid = String(projectId || '').trim();
        return pid ? `aistory.analyzingEntities.${pid}` : '';
    }, [projectId]);
    const [analyzingEntities, setAnalyzingEntities] = useState({});

    useEffect(() => {
        if (!subjectAnalyzingStorageKey) return;
        try {
            const raw = localStorage.getItem(subjectAnalyzingStorageKey);
            if (raw) setAnalyzingEntities(JSON.parse(raw));
        } catch { }
    }, [subjectAnalyzingStorageKey]);

    const persistAnalyzingEntities = useCallback((nextState) => {
        setAnalyzingEntities((prev) => {
            const resolved = typeof nextState === 'function' ? nextState(prev) : nextState;
            const nextMap = (resolved && typeof resolved === 'object') ? resolved : {};
            if (!subjectAnalyzingStorageKey) return nextMap;
            try {
                if (Object.keys(nextMap).length === 0) {
                    localStorage.removeItem(subjectAnalyzingStorageKey);
                } else {
                    localStorage.setItem(subjectAnalyzingStorageKey, JSON.stringify(nextMap));
                }
            } catch { /* ignore storage failures */ }
            return nextMap;
        });
    }, [subjectAnalyzingStorageKey]);

    const analyzingEntitiesRef = useRef(analyzingEntities);
    useEffect(() => {
        analyzingEntitiesRef.current = analyzingEntities;
    }, [analyzingEntities]);

    const getEntityAnalysisTime = (entity) => {
        try {
            const attrs = entity?.custom_attributes ? (typeof entity.custom_attributes === 'string' ? JSON.parse(entity.custom_attributes) : entity.custom_attributes) : {};
            if (attrs?.analysis_result?.status === 'error') {
                return 'ERROR_' + (attrs?.analysis_result?.timestamp || Date.now()); // Ensure mismatch so it gets picked up
            }
            return attrs?.analysis_result?.timestamp || '';
        } catch {
            return '';
        }
    };

    useEffect(() => {
        const checkPoll = async () => {
            const currentAnalyzing = analyzingEntitiesRef.current;
            const analyzingIds = Object.keys(currentAnalyzing);
            if (analyzingIds.length === 0) return;

            try {
                const latestEntities = await fetchEntities(projectId, { include_project_null_episode: true });
                let changed = false;
                const updatesToApply = [];
                
                // Calculate updates BEFORE setAnalyzingEntities so we can iterate them!
                analyzingIds.forEach(id => {
                    const latest = latestEntities.find(e => String(e.id) === id);
                    const trackingData = currentAnalyzing[id];
                    if (!trackingData) return;

                    const initialAnalysisTime = trackingData?.initialAnalysisTime;
                    const startedAt = trackingData?.startedAt || Date.now();

                    if (!latest) {
                        changed = true;
                    } else if (getEntityAnalysisTime(latest) !== initialAnalysisTime) {
                        changed = true;
                        updatesToApply.push({ id, latest });
                    } else if (Date.now() - startedAt > 300000) {
                        changed = true;
                    }
                });

                if (changed) {
                    setAnalyzingEntities(prev => {
                        const next = { ...prev };
                        analyzingIds.forEach(id => {
                            const latest = latestEntities.find(e => String(e.id) === id);
                            const trackingData = next[id];
                            if (!trackingData) return;

                            const initialAnalysisTime = trackingData?.initialAnalysisTime;
                            const startedAt = trackingData?.startedAt || Date.now();

                            if (!latest) {
                                delete next[id];
                            } else if (getEntityAnalysisTime(latest) !== initialAnalysisTime) {
                                delete next[id];
                            } else if (Date.now() - startedAt > 300000) {
                                delete next[id];
                                if (onLog) onLog(`Subject analysis timed out for ${latest.name}`, 'warning');
                            }
                        });

                        if (subjectAnalyzingStorageKey) {
                            try {
                                if (Object.keys(next).length === 0) localStorage.removeItem(subjectAnalyzingStorageKey);
                                else localStorage.setItem(subjectAnalyzingStorageKey, JSON.stringify(next));
                            } catch {}
                        }
                        return next;
                    });
                }
                
                updatesToApply.forEach(({ id, latest }) => {
                    let isError = false;
                    let errMsg = "Unknown error";
                    try {
                        const attrs = typeof latest.custom_attributes === 'string' ? JSON.parse(latest.custom_attributes) : (latest.custom_attributes || {});
                        if (attrs?.analysis_result?.status === 'error') {
                            isError = true;
                            errMsg = attrs?.analysis_result?.message || errMsg;
                        }
                    } catch(e) {}
                    
                    setSelectedEntity(curr => String(curr?.id) === id ? latest : curr);
                    setAllEntities(curr => curr.map(e => String(e.id) === id ? latest : e));
                    setEntities(curr => curr.map(e => String(e.id) === id ? latest : e));
                    setViewingEntity(curr => String(curr?.id) === id ? latest : curr);
                    
                    if (isError) {
                        if (onLog) onLog(`Subject analysis failed for ${latest.name}: ${errMsg}`, "error");
                        showSubjectNotification(`Subject analysis failed for ${latest.name}: ${errMsg}`, "error");
                    } else {
                        if (onLog) onLog(`Subject analysis completed in background: ${latest.name}`, "success");
                    }
                });
            } catch (e) { console.error(e); }
        };

        const timer = setInterval(() => { void checkPoll(); }, 4000);
        return () => clearInterval(timer);
    }, [projectId, fetchEntities, subjectAnalyzingStorageKey, onLog]);
    const [isAdvancedLocalModifying, setIsAdvancedLocalModifying] = useState(false);
    const [isBatchGeneratingEntities, setIsBatchGeneratingEntities] = useState(false);
    const [isStoppingBatchGenerateEntities, setIsStoppingBatchGenerateEntities] = useState(false);
    const [batchEntityProgress, setBatchEntityProgress] = useState(null);
    const [isBatchAnalyzingEntities, setIsBatchAnalyzingEntities] = useState(false);
    const [batchAnalyzeProgress, setBatchAnalyzeProgress] = useState(null);
    const [isBatchReconstructingEntities, setIsBatchReconstructingEntities] = useState(false);
    const [batchReconstructProgress, setBatchReconstructProgress] = useState(null);
    const [isReconstructingEntity, setIsReconstructingEntity] = useState(false);
    const [reconstructProgress, setReconstructProgress] = useState(null);
    const [pickerConfig, setPickerConfig] = useState({ isOpen: false, callback: null });
    const [subjectNotification, setSubjectNotification] = useState(null);
    const [subjectImageJobs, setSubjectImageJobs] = useState({});
    const [stoppingSubjectImageJobs, setStoppingSubjectImageJobs] = useState({});
    const [entityOssPersistBusy, setEntityOssPersistBusy] = useState({});
    const [subjectGenerationHistory, setSubjectGenerationHistory] = useState([]);
    const [subjectGenerationHistoryLoading, setSubjectGenerationHistoryLoading] = useState(false);
    const [subjectGenerationHistoryDeletingId, setSubjectGenerationHistoryDeletingId] = useState('');
    const [showAiEntityCreateModal, setShowAiEntityCreateModal] = useState(false);
    const [isGeneratingRow, setIsGeneratingRow] = useState(false);
    const [isAiEntityCreating, setIsAiEntityCreating] = useState(false);
    const [aiEntityCreateReport, setAiEntityCreateReport] = useState(null);
    const [aiReuseEntityTypeFilter, setAiReuseEntityTypeFilter] = useState('all');
    const [isAiUploadAnalyzing, setIsAiUploadAnalyzing] = useState(false);
    const [aiUploadedAsset, setAiUploadedAsset] = useState(null);
    const [aiUploadedAssetAnalysis, setAiUploadedAssetAnalysis] = useState('');
    const [aiEntityCreateForm, setAiEntityCreateForm] = useState({
        type: 'character',
        name: '',
        nameEn: '',
        attributes: '',
        reuseEntityIds: [],
    });
    const subjectImageJobsRef = useRef({});
    const subjectHistoryJobPresenceRef = useRef({});
    const subjectImageJobPollingRef = useRef(false);
    const subjectImageJobPollTokenRef = useRef(0);
    const recentlyCompletedSubjectImageUrlsRef = useRef({});
    const allEntitiesRef = useRef([]);
    const onMainEnvironmentImageReadyRef = useRef(null);
    const quadCellStoreRef = useRef(new Map());
    const quadCellInflightRef = useRef({});
    const quadSheetRepairRef = useRef(new Set());
    const loadEntitiesRef = useRef(async () => []);
    const RECENT_SUBJECT_IMAGE_URL_TTL_MS = 1000 * 60 * 10;
    const subjectImageJobTerminalLogRef = useRef(new Set());
    const subjectBatchGenerateStopRequestedRef = useRef(false);
    const subjectBatchGenerateSessionRef = useRef('');
    const subjectBatchGenerateActiveJobsRef = useRef(new Map());
    const subjectBatchAnalyzeStopRequestedRef = useRef(false);
    const subjectBatchAnalyzeSessionRef = useRef('');
    const subjectBatchReconstructStopRequestedRef = useRef(false);
    const subjectBatchReconstructSessionRef = useRef('');
    const subjectBatchReconstructActiveJobsRef = useRef(new Map());

    const normalizeAiEntityType = useCallback((rawType) => {
        const stable = String(rawType || '').trim().toLowerCase();
        if (stable.includes('char') || stable === '角色') return 'character';
        if (stable.includes('env') || stable.includes('scene') || stable === '环境') return 'environment';
        if (stable.includes('prop') || stable === '道具') return 'prop';
        if (stable.includes('poster') || stable.includes('cover') || stable === '海报' || stable === '封面') return 'poster';
        return 'character';
    }, []);

    const fetchEntityDesignSystemPrompt = useCallback(async (entityType) => {
        const stableType = normalizeAiEntityType(entityType);
        const typePromptPath = stableType === 'prop'
            ? 'skills/scene_analysis_feature_stack/entity_design_prop.md'
            : stableType === 'environment'
                ? 'skills/scene_analysis_feature_stack/entity_design_environment_and_poster.md'
                : stableType === 'poster'
                    ? 'skills/scene_analysis_feature_stack/entity_design_environment_and_poster.md'
                    : 'skills/scene_analysis_feature_stack/entity_design_character.md';
        const [commonPromptRes, typePromptRes] = await Promise.all([
            fetchPrompt('skills/scene_analysis_feature_stack/entity_design_common.md').catch(() => null),
            fetchPrompt(typePromptPath).catch(() => null),
        ]);
        return [commonPromptRes?.content, typePromptRes?.content]
            .map((value) => String(value || '').trim())
            .filter(Boolean)
            .join('\n\n');
    }, [normalizeAiEntityType]);

    const getAiEntityTypePromptHint = useCallback((entityType) => {
        const stableType = normalizeAiEntityType(entityType);
        if (stableType === 'character') {
            return t(
                '建议输入：角色定位、年龄区间、外形特征、服装元素、身份职业、情绪气质、动作特征、与其他角色关系。',
                'Suggestions: role positioning, age range, visual traits, costume elements, identity/profession, mood/temperament, action characteristics, and relationship to other characters.'
            );
        }
        if (stableType === 'prop') {
            return t(
                '建议输入：道具材质、尺寸、年代风格、磨损状态、关键用途、交互方式、危险等级或功能限制。',
                'Suggestions: prop material, scale, period style, wear condition, key usage, interaction style, and risk/function constraints.'
            );
        }
        if (stableType === 'environment') {
            return t(
                '建议输入：空间类型、场景时间、主色温、光照氛围、建筑/陈设风格、可拍摄机位特征、与剧情关系。',
                'Suggestions: space type, scene time, color temperature, lighting mood, architecture/decor style, camera-friendly characteristics, and narrative relationship.'
            );
        }
        return t(
            '建议输入：海报构图重点、主体阵列、视觉风格关键词、文案语气、版式密度、品牌或作品辨识元素。',
            'Suggestions: poster composition focus, subject arrangement, visual style keywords, copy tone, layout density, and branding/story identity elements.'
        );
    }, [normalizeAiEntityType, t]);

    const buildEntityIndexToken = useCallback((entityType, entityName) => {
        const stableType = normalizeAiEntityType(entityType);
        const stableName = String(entityName || '').trim();
        if (!stableName) return '';
        if (stableType === 'character') return `CHAR:[@${stableName}]`;
        if (stableType === 'environment') return `ENV:[${stableName}]`;
        if (stableType === 'prop') return `PROP:[${stableName}]`;
        return `COVER:[${stableName}]`;
    }, [normalizeAiEntityType]);

    const isAiReuseEntityAllowed = useCallback((targetType, candidateType) => {
        const stableTarget = normalizeAiEntityType(targetType);
        const stableCandidate = normalizeAiEntityType(candidateType);
        if (stableTarget === 'poster') return true;
        return stableTarget === stableCandidate;
    }, [normalizeAiEntityType]);

    const buildManualSubjectIndexInput = useCallback((formState) => {
        const stableType = normalizeAiEntityType(formState?.type);
        const stableName = String(formState?.name || '').trim();
        const stableNameEn = String(formState?.nameEn || '').trim();
        const stableAttributes = String(formState?.attributes || '').trim();
        const subjectToken = buildEntityIndexToken(stableType, stableName || stableNameEn || 'Unnamed Subject');

        const selectedRefs = (Array.isArray(formState?.reuseEntityIds) ? formState.reuseEntityIds : [])
            .map((id) => (allEntities || []).find((entity) => String(entity?.id || '') === String(id || '')))
            .filter((entity) => isAiReuseEntityAllowed(stableType, entity?.type))
            .filter(Boolean)
            .map((entity) => {
                const primary = buildEntityIndexToken(entity.type, entity.name || entity.name_en || String(entity.id));
                const secondary = entity.name_en || entity.name || '';
                return secondary && secondary.toLowerCase() !== String(entity.name || '').toLowerCase() 
                    ? `${primary} (${secondary})` 
                    : primary;
            });

        const lines = [
            'Subject Index (Manual Asset Addition Request)',
            '---',
            `[Target Type] ${stableType}`,
            `[Target Subject] ${subjectToken}`,
            stableNameEn ? `[Target Subject EN] ${stableNameEn}` : '',
            '[Entity Attributes]',
            stableAttributes,
            '[Action Characteristics]',
            stableAttributes,
            '[Existing Subjects For Reuse (Optional)]',
            selectedRefs.length > 0 ? selectedRefs.map((line, idx) => `${idx + 1}. ${line}`).join('\n') : '(none)',
            '---',
            'Please return only import-ready SUBJECTS_JSON with keys: characters, props, environments, covers, posters.',
        ].filter(Boolean);

        return lines.join('\n');
    }, [allEntities, buildEntityIndexToken, isAiReuseEntityAllowed, normalizeAiEntityType]);

    const importSubjectsJsonDirectly = useCallback(async (subjectsJson) => {
        const payload = (subjectsJson && typeof subjectsJson === 'object') ? subjectsJson : {};
        const sectionToType = {
            characters: 'character',
            props: 'prop',
            environments: 'environment',
            covers: 'poster',
            posters: 'poster',
        };
        const normalizeImportEntityKey = (type, rawName) => {
            const stableType = String(type || '').trim().toLowerCase();
            const stableName = String(rawName || '').trim().toLowerCase();
            if (!stableType || !stableName) return '';
            return `${stableType}::${stableName}`;
        };
        const currentEpisodeId = String(currentEpisode?.id || '').trim();
        const isActiveEntityRow = (entity) => !entity?.is_deleted;
        const isSameEpisodeEntity = (entity) => {
            const entityEpisodeId = String(entity?.episode_id || '').trim();
            return Boolean(currentEpisodeId && entityEpisodeId && entityEpisodeId === currentEpisodeId);
        };
        const resolveImportEpisodeNumber = (episode, epIndex = -1) => {
            if (!episode || episode?.is_deleted) return 0;
            const info = episode?.episode_info && typeof episode.episode_info === 'object'
                ? episode.episode_info
                : {};
            const nestedGlobal = info?.e_global_info && typeof info.e_global_info === 'object'
                ? info.e_global_info
                : {};
            const candidates = [
                episode?.episode_number,
                info?.episode_number,
                info?.episode_script_episode_number,
                info?.story_dna_episode_number,
                info?.index,
                nestedGlobal?.episode_script_episode_number,
                nestedGlobal?.story_dna_episode_number,
                parseEpisodeNumberFromText(episode?.title),
                parseEpisodeNumberFromText(info?.script_title),
                epIndex >= 0 ? epIndex + 1 : null,
            ];
            for (const candidate of candidates) {
                const parsed = Number(candidate);
                if (Number.isFinite(parsed) && parsed > 0) return parsed;
            }
            return 0;
        };
        const episodeList = Array.isArray(episodes) ? episodes : [];
        const episodeById = new Map(
            episodeList
                .filter((ep) => ep && !ep?.is_deleted && String(ep?.id || '').trim())
                .map((ep) => [String(ep.id).trim(), ep])
        );
        const currentEpisodeNumber = (() => {
            const ep = episodeById.get(currentEpisodeId) || currentEpisode;
            if (!ep || ep?.is_deleted) return 0;
            const epIndex = episodeList.findIndex((item) => String(item?.id || '').trim() === currentEpisodeId);
            return resolveImportEpisodeNumber(ep, epIndex);
        })();
        const isPriorEpisodeEntity = (entity) => {
            const entityEpisodeId = String(entity?.episode_id || '').trim();
            if (!currentEpisodeId || !entityEpisodeId || entityEpisodeId === currentEpisodeId) return false;
            const sourceEpisode = episodeById.get(entityEpisodeId);
            if (!sourceEpisode || sourceEpisode?.is_deleted) return false;
            if (!currentEpisodeNumber) return false;
            const sourceIndex = episodeList.findIndex((item) => String(item?.id || '').trim() === entityEpisodeId);
            const sourceNumber = resolveImportEpisodeNumber(sourceEpisode, sourceIndex);
            return Boolean(sourceNumber && sourceNumber < currentEpisodeNumber);
        };
        const pickCrossEpisodeReuseEntity = (entityType, name, nameEn) => {
            const keys = new Set(
                [name, nameEn]
                    .map((item) => normalizeImportEntityKey(entityType, item))
                    .filter(Boolean)
            );
            if (!keys.size || !currentEpisodeId || !currentEpisodeNumber) return null;
            const matches = (allEntities || []).filter((entity) => {
                if (!isActiveEntityRow(entity) || !isPriorEpisodeEntity(entity)) return false;
                if (String(entity?.type || '').trim().toLowerCase() !== entityType) return false;
                const entityKeys = [entity?.name, entity?.name_en]
                    .map((item) => normalizeImportEntityKey(entityType, item))
                    .filter(Boolean);
                return entityKeys.some((key) => keys.has(key));
            });
            if (!matches.length) return null;
            return matches.sort((a, b) => {
                const aEpId = String(a?.episode_id || '').trim();
                const bEpId = String(b?.episode_id || '').trim();
                const aEp = episodeById.get(aEpId);
                const bEp = episodeById.get(bEpId);
                const aNum = aEp ? resolveImportEpisodeNumber(aEp) : 0;
                const bNum = bEp ? resolveImportEpisodeNumber(bEp) : 0;
                if (bNum !== aNum) return bNum - aNum; // nearest prior episode first
                const aImg = String(a?.image_url || '').trim() ? 1 : 0;
                const bImg = String(b?.image_url || '').trim() ? 1 : 0;
                if (bImg !== aImg) return bImg - aImg;
                return (Number(b?.id) || 0) - (Number(a?.id) || 0);
            })[0];
        };
        const existingEntityMap = new Map();
        for (const entity of (allEntities || [])) {
            if (!isActiveEntityRow(entity)) continue;
            const stableType = String(entity?.type || '').trim().toLowerCase();
            if (!stableType) continue;
            const keyA = normalizeImportEntityKey(stableType, entity?.name);
            const keyB = normalizeImportEntityKey(stableType, entity?.name_en);
            // Prefer current-episode rows for "already exists" skip checks.
            const preferCurrent = (prev, next) => {
                if (!prev) return next;
                if (isSameEpisodeEntity(next) && !isSameEpisodeEntity(prev)) return next;
                return prev;
            };
            if (keyA) existingEntityMap.set(keyA, preferCurrent(existingEntityMap.get(keyA), entity));
            if (keyB) existingEntityMap.set(keyB, preferCurrent(existingEntityMap.get(keyB), entity));
        }
        const existingNameKeySet = new Set(existingEntityMap.keys());

        const importedSubjectCounts = { character: 0, prop: 0, environment: 0, poster: 0 };
        const createdSubjectItems = [];
        const skippedSubjectItems = [];

        for (const [section, entityType] of Object.entries(sectionToType)) {
            const rows = Array.isArray(payload?.[section]) ? payload[section] : [];
            for (const row of rows) {
                const name = String(row?.name || row?.name_cn || row?.label || '').trim();
                const nameEn = String(row?.name_en || '').trim();
                if (!name && !nameEn) continue;
                const keyA = normalizeImportEntityKey(entityType, name);
                const keyB = normalizeImportEntityKey(entityType, nameEn);
                if ((keyA && existingNameKeySet.has(keyA)) || (keyB && existingNameKeySet.has(keyB))) {
                    const existingMatch = (keyA && existingEntityMap.get(keyA)) || (keyB && existingEntityMap.get(keyB)) || null;
                    // Same episode: skip. Other episode + same name + not deleted: clone for Sync / reuse.
                    if (isSameEpisodeEntity(existingMatch)) {
                        skippedSubjectItems.push({
                            type: entityType,
                            name: name || nameEn,
                            reason: 'exists',
                            reusedEntityId: existingMatch?.id || null,
                            reusedEntityName: existingMatch?.name || existingMatch?.name_en || null,
                            reusedImageUrl: existingMatch?.image_url || null,
                            reusedDependencyPolicy: 'same_name_other_episode_active',
                        });
                        continue;
                    }
                    const reusedEntity = pickCrossEpisodeReuseEntity(entityType, name, nameEn);
                    if (reusedEntity) {
                        row.old_id = reusedEntity.id;
                        row.description_cn = row.description_cn || reusedEntity.description_cn || reusedEntity.description || '';
                        row.base_name_en = row.base_name_en || reusedEntity.base_name_en || reusedEntity.name_en || '';
                        row.role = row.role || reusedEntity.role || '';
                        row.archetype = row.archetype || reusedEntity.archetype || reusedEntity.action_characteristics || '';
                        row.gender = row.gender || reusedEntity.gender || '';
                        row.appearance_cn = row.appearance_cn || reusedEntity.appearance_cn || '';
                        row.clothing = row.clothing || reusedEntity.clothing || '';
                        row.atmosphere = row.atmosphere || reusedEntity.atmosphere || '';
                        row.visual_params = row.visual_params || reusedEntity.visual_params || '';
                        row.narrative_description = row.narrative_description || reusedEntity.narrative_description || '';
                        // proceed to create
                    } else {
                        skippedSubjectItems.push({
                            type: entityType,
                            name: name || nameEn,
                            reason: 'exists',
                            reusedEntityId: existingMatch?.id || null,
                            reusedEntityName: existingMatch?.name || existingMatch?.name_en || null,
                            reusedImageUrl: existingMatch?.image_url || null,
                            reusedDependencyPolicy: 'same_name_other_episode_active',
                        });
                        continue;
                    }
                }

                const payloadRow = {
                    name: name || nameEn,
                    name_en: nameEn || undefined,
                    base_name_en: String(row?.base_name_en || '').trim() || nameEn || undefined,
                    type: entityType,
                    episode_id: currentEpisode?.id || undefined,
                    description: String(row?.generation_prompt_cn || row?.description_cn || row?.description || row?.entity_attributes || '').trim(),
                    generation_prompt_cn: String(row?.generation_prompt_cn || '').trim() || undefined,
                    role: String(row?.role || '').trim() || undefined,
                    archetype: String(row?.archetype || row?.action_characteristics || '').trim() || undefined,
                    gender: String(row?.gender || '').trim() || undefined,
                    appearance_cn: String(row?.appearance_cn || '').trim() || undefined,
                    clothing: String(row?.clothing || '').trim() || undefined,
                    action_characteristics: String(row?.action_characteristics || row?.archetype || '').trim() || undefined,
                    atmosphere: String(row?.atmosphere || '').trim() || undefined,
                    visual_params: String(row?.visual_params || '').trim() || undefined,
                    narrative_description: String(row?.narrative_description || '').trim() || undefined,
                    custom_attributes: {
                        source: 'subject_library_manual_entity_design',
                        ...(row?.id || row?.old_id ? { cloned_from_entity_id: parseInt(row.id || row.old_id) || undefined } : {})
                    },
                };

                const created = await createEntity(projectId, payloadRow);
                createdSubjectItems.push(created);
                importedSubjectCounts[entityType] += 1;
                if (keyA) existingNameKeySet.add(keyA);
                if (keyB) existingNameKeySet.add(keyB);
            }
        }

        return { importedSubjectCounts, createdSubjectItems, skippedSubjectItems };
    }, [allEntities, currentEpisode, episodes, projectId]);

    const formatAiEntityCreateReport = useCallback((importReport) => {
        const imported = importReport?.importedSubjectCounts || {};
        const createdSubjectItems = Array.isArray(importReport?.createdSubjectItems) ? importReport.createdSubjectItems : [];
        const skippedSubjectItems = Array.isArray(importReport?.skippedSubjectItems) ? importReport.skippedSubjectItems : [];

        const byType = {
            character: Number(imported.character || 0),
            prop: Number(imported.prop || 0),
            environment: Number(imported.environment || 0),
            poster: Number(imported.poster || 0),
        };
        const importedTotal = byType.character + byType.prop + byType.environment + byType.poster;

        const skippedReasonStats = skippedSubjectItems.reduce((acc, item) => {
            const reason = String(item?.reason || 'unknown').trim().toLowerCase();
            acc[reason] = (acc[reason] || 0) + 1;
            return acc;
        }, {});

        const reasonLabel = (reason) => {
            if (reason === 'exists') return t('已存在实体，复用跳过', 'Already exists, reused and skipped');
            if (reason === 'unknown') return t('未知原因', 'Unknown reason');
            return reason;
        };

        const skippedReasonLines = Object.entries(skippedReasonStats)
            .map(([reason, count]) => `- ${reasonLabel(reason)}: ${count}`);

        const skippedItemPreview = skippedSubjectItems
            .slice(0, 12)
            .map((item, idx) => {
                const itemType = String(item?.type || '').trim() || 'unknown';
                const itemName = String(item?.name || '').trim() || 'unnamed';
                const itemReason = reasonLabel(String(item?.reason || 'unknown').trim().toLowerCase());
                const reusedTarget = String(item?.reusedEntityName || '').trim() || (item?.reusedEntityId ? `#${item.reusedEntityId}` : '');
                const reusedLine = reusedTarget
                    ? t(` -> 复用依赖: ${reusedTarget}`, ` -> reused dependency: ${reusedTarget}`)
                    : '';
                return `${idx + 1}. [${itemType}] ${itemName} (${itemReason})${reusedLine}`;
            });

        const createdPreview = createdSubjectItems
            .slice(0, 12)
            .map((item, idx) => `${idx + 1}. [${String(item?.type || '').trim() || 'unknown'}] ${String(item?.name || item?.name_en || item?.id || '').trim()}`);

        const summary = t(
            `AI 新增实体完成：新增 ${importedTotal}，跳过 ${skippedSubjectItems.length}。`,
            `AI entity creation completed: imported ${importedTotal}, skipped ${skippedSubjectItems.length}.`
        );

        const details = [
            summary,
            '',
            t('导入统计：', 'Import counts:'),
            `- ${t('角色', 'character')}: ${byType.character}`,
            `- ${t('道具', 'prop')}: ${byType.prop}`,
            `- ${t('环境', 'environment')}: ${byType.environment}`,
            `- ${t('海报', 'poster')}: ${byType.poster}`,
            '',
            t('跳过原因统计：', 'Skipped reason counts:'),
            ...(skippedReasonLines.length > 0 ? skippedReasonLines : [`- ${t('无', 'none')}`]),
            '',
            t('新增条目（最多12条）：', 'Created items (up to 12):'),
            ...(createdPreview.length > 0 ? createdPreview : [`- ${t('无', 'none')}`]),
            '',
            t('跳过条目（最多12条）：', 'Skipped items (up to 12):'),
            ...(skippedItemPreview.length > 0 ? skippedItemPreview : [`- ${t('无', 'none')}`]),
        ].join('\n');

        return { summary, details };
    }, [t]);
    const subjectImageJobStorageKey = useMemo(() => {
        const pid = String(projectId || '').trim();
        return pid ? `aistory.subjectImageJobs.${pid}` : '';
    }, [projectId]);
    const SUBJECT_IMAGE_JOB_TTL_MS = 1000 * 60 * 60 * 6;
    const SUBJECT_IMAGE_JOB_MAX_RUNNING_MS = 1000 * 60 * 20;
    // False "callback wait exhausted" (~28800s skew) often recovers to succeeded within a few minutes.
    const SUBJECT_IMAGE_JOB_FALSE_EXHAUST_GRACE_MS = 1000 * 60 * 4;

    const getTempMediaFilenameFromUrl = useCallback((url) => {
        const rawUrl = String(url || '').trim();
        if (!rawUrl) return '';
        try {
            const parsed = new URL(rawUrl, window.location.origin);
            const pathname = String(parsed.pathname || '').trim();
            if (!pathname) return '';
            const parts = pathname.split('/').filter(Boolean);
            return String(parts[parts.length - 1] || '').trim();
        } catch {
            return '';
        }
    }, []);

    const buildSubjectJobMeta = useCallback((entityId, jobKind = 'generate', base = {}) => ({
        ownerPage: SUBJECT_IMAGE_JOB_OWNER_PAGE,
        ownerScopeType: 'project',
        ownerScopeId: String(projectId || '').trim(),
        ownerEntityId: String(entityId || '').trim(),
        jobKind: jobKind === 'reconstruct' ? 'reconstruct' : 'generate',
        previousStableImageUrl: String(base?.previousStableImageUrl || '').trim(),
        statusFailureCount: Math.max(0, Number(base?.statusFailureCount || 0) || 0),
        lastStatusError: String(base?.lastStatusError || '').trim(),
        lastPolledAt: Number(base?.lastPolledAt || 0) || 0,
        persistWaitStartedAt: Number(base?.persistWaitStartedAt || 0) || 0,
        lastPersistWaitLogAt: Number(base?.lastPersistWaitLogAt || 0) || 0,
    }), [projectId]);

    const describeSubjectJobOwner = useCallback((payload, entityId) => {
        const stableEntityId = String(payload?.ownerEntityId || entityId || '').trim() || 'unknown-entity';
        const stableScopeId = String(payload?.ownerScopeId || projectId || '').trim() || 'unknown-project';
        const stableJobKind = payload?.jobKind === 'reconstruct' ? 'reconstruct' : 'generate';
        return `subject-library/project:${stableScopeId}/entity:${stableEntityId}/${stableJobKind}`;
    }, [projectId]);

    const extractSubjectHistoryField = useCallback((item, fieldName) => {
        if (!item || typeof item !== 'object') return '';
        const metadata = item?.metadata && typeof item.metadata === 'object' ? item.metadata : {};
        const payload = item?.payload && typeof item.payload === 'object' ? item.payload : {};
        const context = item?.context && typeof item.context === 'object' ? item.context : {};
        const directValue = item?.[fieldName];
        if (directValue !== undefined && directValue !== null && String(directValue).trim() !== '') return directValue;
        const metaValue = metadata?.[fieldName];
        if (metaValue !== undefined && metaValue !== null && String(metaValue).trim() !== '') return metaValue;
        const payloadValue = payload?.[fieldName];
        if (payloadValue !== undefined && payloadValue !== null && String(payloadValue).trim() !== '') return payloadValue;
        const contextValue = context?.[fieldName];
        if (contextValue !== undefined && contextValue !== null && String(contextValue).trim() !== '') return contextValue;
        return '';
    }, []);

    const normalizeSubjectGenerationHistory = useCallback((items) => {
        const list = Array.isArray(items) ? items : [];
        return list
            .map((item) => {
                const result = item?.result;
                const resultUrl = typeof result === 'string'
                    ? String(result).trim()
                    : String(result?.url || result?.result_url || result?.image_url || '').trim();
                const jobKind = String(extractSubjectHistoryField(item, 'jobKind') || '').trim().toLowerCase();
                return {
                    ...item,
                    entityId: String(extractSubjectHistoryField(item, 'entity_id') || extractSubjectHistoryField(item, 'ownerEntityId') || '').trim(),
                    projectId: String(extractSubjectHistoryField(item, 'project_id') || extractSubjectHistoryField(item, 'ownerScopeId') || '').trim(),
                    subjectName: String(extractSubjectHistoryField(item, 'subject_name') || extractSubjectHistoryField(item, 'entity_name') || '').trim(),
                    resultUrl,
                    displayLabel: jobKind === 'reconstruct' ? t('主体重构', 'Subject Reconstruction') : t('主体生图', 'Subject Image Generation'),
                    createdAtMs: Date.parse(String(item?.created_at || item?.started_at || item?.finished_at || '')) || 0,
                    model: extractSubjectHistoryField(item, 'model') || extractSubjectHistoryField(item, 'source_model'),
                    duration: extractSubjectHistoryField(item, 'duration'),
                };
            })
            .sort((a, b) => (b.createdAtMs || 0) - (a.createdAtMs || 0));
    }, [extractSubjectHistoryField, t]);

    const fetchSubjectGenerationHistory = useCallback(async (entity, options = {}) => {
        const silent = Boolean(options?.silent);
        const stableEntityId = String(entity?.id || entity || '').trim();
        const stableProjectId = String(projectId || '').trim();
        if (!stableEntityId) {
            if (!silent) {
                setSubjectGenerationHistory([]);
            }
            return;
        }

        if (!silent) {
            setSubjectGenerationHistoryLoading(true);
        }
        try {
            const pageSize = 120;
            const maxPages = 8;
            const matched = [];

            for (let page = 0; page < maxPages; page += 1) {
                const data = await fetchAssets({
                    type: 'image',
                    entity_id: stableEntityId,
                    project_id: stableProjectId || undefined,
                    episode_id: currentEpisode?.id || undefined,
                    current_project_asset: 'all',
                    skip: page * pageSize,
                    limit: pageSize,
                });
                const rows = Array.isArray(data) ? data : [];
                if (!rows.length) break;

                const pageMatched = rows.filter((item) => {
                    const meta = item?.meta_info && typeof item.meta_info === 'object' ? item.meta_info : {};
                    const itemEntityId = String(
                        meta?.entity_id
                        || meta?.ownerEntityId
                        || item?.entity_id
                        || item?.ownerEntityId
                        || ''
                    ).trim();
                    if (itemEntityId !== stableEntityId) return false;

                    if (stableProjectId) {
                        const itemProjectId = String(
                            meta?.project_id
                            || meta?.ownerScopeId
                            || item?.project_id
                            || item?.projectId
                            || ''
                        ).trim();
                        if (itemProjectId && itemProjectId !== stableProjectId) return false;
                    }

                    return String(item.type).toLowerCase() === 'image';
                });

                matched.push(...pageMatched);
                if (matched.length >= 24 || rows.length < pageSize) break;
            }

            const filtered = matched.map((item) => {
                const meta = item?.meta_info && typeof item.meta_info === 'object' ? item.meta_info : {};
                return {
                    id: item.id,
                    job_id: item.id,
                    status: 'completed',
                    resultUrl: item.url,
                    displayLabel: item.remark || t('主体生图', 'Subject Image Generation'),
                    createdAtMs: Date.parse(item.created_at || '') || 0,
                    created_at: item.created_at,
                    kind: 'asset',
                    model: meta?.model || meta?.source_model,
                    duration: meta?.duration
                };
            }).sort((a, b) => (b.createdAtMs || 0) - (a.createdAtMs || 0));
            setSubjectGenerationHistory((prev) => {
                const next = filtered.slice(0, 12);
                if (next.length === 0 && silent && Array.isArray(prev) && prev.length > 0) {
                    return prev;
                }
                return next;
            });
        } catch (e) {
            onLog?.(`Failed to load subject generation history: ${e?.response?.data?.detail || e?.message || 'unknown error'}`, 'error');
            if (!silent) {
                setSubjectGenerationHistory([]);
            }
        } finally {
            if (!silent) {
                setSubjectGenerationHistoryLoading(false);
            }
        }
    }, [currentEpisode?.id, onLog, t, projectId]);

    useEffect(() => {
        if (!selectedEntity?.id) {
            setSubjectGenerationHistory([]);
            return;
        }
        fetchSubjectGenerationHistory(selectedEntity);
    }, [fetchSubjectGenerationHistory, selectedEntity]);

    const handleDeleteSubjectGenerationHistoryItem = useCallback(async (item) => {
        const assetId = String(item?.id || '').trim();
        if (!assetId || !selectedEntity?.id) return;

        setSubjectGenerationHistoryDeletingId(assetId);
        try {
            await deleteAsset(assetId);
            setAssets((prev) => (Array.isArray(prev) ? prev.filter((asset) => String(asset?.id || '').trim() !== assetId) : prev));
            setAssetNameFilter((prev) => (String(prev || '').trim() === assetId ? '' : prev));
            await fetchSubjectGenerationHistory(selectedEntity);
            onLog?.(t('主体历史图片已删除。', 'Subject history image deleted.'), 'warning');
        } catch (e) {
            onLog?.(t('删除历史图片失败：', 'Failed to delete subject history image: ') + (e?.response?.data?.detail || e?.message || 'unknown error'), 'error');
        } finally {
            setSubjectGenerationHistoryDeletingId('');
        }
    }, [fetchSubjectGenerationHistory, onLog, selectedEntity, t]);

    const showSubjectNotification = useCallback((message, type = 'success') => {
        setSubjectNotification({ message, type });
        setTimeout(() => setSubjectNotification(null), 3000);
    }, []);

    const openAiEntityCreateModal = useCallback(() => {
        setAiEntityCreateReport(null);
        setAiReuseEntityTypeFilter('all');
        setIsAiUploadAnalyzing(false);
        setAiUploadedAsset(null);
        setAiUploadedAssetAnalysis('');
        setAiEntityCreateForm({
            type: normalizeAiEntityType(subTab),
            name: '',
            nameEn: '',
            attributes: '',
            reuseEntityIds: [],
        });
        setShowAiEntityCreateModal(true);
    }, [normalizeAiEntityType, subTab]);

    useEffect(() => {
        const targetType = normalizeAiEntityType(aiEntityCreateForm?.type);
        if (targetType !== 'poster') {
            setAiReuseEntityTypeFilter(targetType);
        }

        const allowedIds = new Set(
            (allEntities || [])
                .filter((entity) => isAiReuseEntityAllowed(targetType, entity?.type))
                .map((entity) => String(entity?.id || '').trim())
                .filter(Boolean)
        );

        setAiEntityCreateForm((prev) => {
            const nextIds = (Array.isArray(prev?.reuseEntityIds) ? prev.reuseEntityIds : [])
                .map((id) => String(id || '').trim())
                .filter((id) => allowedIds.has(id));
            const prevIds = Array.isArray(prev?.reuseEntityIds) ? prev.reuseEntityIds.map((id) => String(id || '').trim()) : [];
            if (nextIds.length === prevIds.length && nextIds.every((id, idx) => id === prevIds[idx])) {
                return prev;
            }
            return { ...prev, reuseEntityIds: nextIds };
        });
    }, [aiEntityCreateForm?.type, allEntities, isAiReuseEntityAllowed, normalizeAiEntityType]);

    const aiReusableEntities = useMemo(() => {
        const targetType = normalizeAiEntityType(aiEntityCreateForm?.type);
        const effectiveFilter = targetType === 'poster' ? aiReuseEntityTypeFilter : targetType;
        const filteredByType = (allEntities || []).filter((entity) => {
            if (!isAiReuseEntityAllowed(targetType, entity?.type)) return false;
            if (effectiveFilter === 'all') return true;
            return normalizeAiEntityType(entity?.type) === effectiveFilter;
        });
        return filteredByType;
    }, [aiEntityCreateForm?.type, aiReuseEntityTypeFilter, allEntities, isAiReuseEntityAllowed, normalizeAiEntityType]);

    const handleAiEntityAssetUploadAndAnalyze = useCallback(async (file) => {
        if (!file) return;
        setIsAiUploadAnalyzing(true);
        setAiUploadedAssetAnalysis('');
        try {
            const uploadedAsset = await uploadAsset(file, {
                asset_type: 'subject',
                remark: `ai_entity_modal_upload:${String(aiEntityCreateForm?.type || '').trim()}`,
            });
            setAiUploadedAsset(uploadedAsset);

            const analysisResp = await analyzeAssetImage(uploadedAsset?.id);
            const analysisText = String(analysisResp?.result || '').trim();
            setAiUploadedAssetAnalysis(analysisText);

            if (analysisText) {
                setAiEntityCreateForm((prev) => {
                    const prevAttrs = String(prev?.attributes || '').trim();
                    const injected = `${t('参考资产反推结果', 'Reference asset reverse-analysis')}:\n${analysisText}`;
                    const nextAttrs = prevAttrs
                        ? `${prevAttrs}\n\n${injected}`
                        : injected;
                    return { ...prev, attributes: nextAttrs };
                });
                showSubjectNotification(t('资产反推完成，已回填到属性描述。', 'Asset reverse-analysis completed and appended to attributes.'), 'success');
            } else {
                showSubjectNotification(t('资产反推返回为空，请手动补充属性描述。', 'Asset reverse-analysis returned empty. Please add attributes manually.'), 'warning');
            }
        } catch (error) {
            const detail = error?.response?.data?.detail || error?.message || String(error);
            setAiUploadedAssetAnalysis(`${t('资产反推失败：', 'Asset reverse-analysis failed: ')}${detail}`);
            showSubjectNotification(`${t('上传或反推失败：', 'Upload or reverse-analysis failed: ')}${detail}`, 'error');
        } finally {
            setIsAiUploadAnalyzing(false);
        }
    }, [aiEntityCreateForm?.type, analyzeAssetImage, showSubjectNotification, t]);

    const handleSubmitAiEntityCreate = useCallback(async () => {
        const stableName = String(aiEntityCreateForm?.name || '').trim();
        const stableAttrs = String(aiEntityCreateForm?.attributes || '').trim();
        if (!stableName) {
            alert(t('请先填写实体名称。', 'Please enter an entity name first.'));
            return;
        }
        if (!stableAttrs) {
            alert(t('请先填写属性描述。', 'Please enter the attribute description first.'));
            return;
        }

        setIsAiEntityCreating(true);
        setAiEntityCreateReport(null);
        try {
            const systemPrompt = String(await fetchEntityDesignSystemPrompt(aiEntityCreateForm?.type) || '').trim();
            if (!systemPrompt && onLog) {
                onLog('entity design common+type prompts are empty or unavailable, continuing with default routing.', 'warning');
            }

            const stableTargetType = normalizeAiEntityType(aiEntityCreateForm?.type);
            const sanitizedReuseEntityIds = (Array.isArray(aiEntityCreateForm?.reuseEntityIds) ? aiEntityCreateForm.reuseEntityIds : [])
                .map((id) => String(id || '').trim())
                .filter(Boolean)
                .filter((id) => {
                    const entity = (allEntities || []).find((item) => String(item?.id || '').trim() === id);
                    return isAiReuseEntityAllowed(stableTargetType, entity?.type);
                });
            const sanitizedForm = { ...aiEntityCreateForm, reuseEntityIds: sanitizedReuseEntityIds };
            const inputText = buildManualSubjectIndexInput(sanitizedForm);
            const scriptAnalysisApiId = Number(localStorage.getItem('func_api_script_analysis') || 0) || null;

            const result = await analyzeScene(
                inputText,
                systemPrompt || null,
                null,
                currentEpisode?.id || null,
                null,
                null,
                null,
                projectId,
                'script_analysis',
                scriptAnalysisApiId,
                'entity_design'
            );

            const backendSubjectsJson = (result?.subjects_json && typeof result.subjects_json === 'object')
                ? result.subjects_json
                : null;
            const analyzedText = String(result?.analysis || result?.text || result?.result || '').trim();

            let importReport = null;
            if (typeof onImportText === 'function') {
                importReport = await onImportText(analyzedText || JSON.stringify(backendSubjectsJson || {}, null, 2), 'json', {
                    onLog,
                    projectId,
                    episodeId: currentEpisode?.id || null,
                    subjectsJson: backendSubjectsJson || null,
                    suppressAlerts: true,
                });
            } else if (backendSubjectsJson) {
                importReport = await importSubjectsJsonDirectly(backendSubjectsJson);
            }

            if (projectId) {
                const latest = await fetchEntities(projectId, {
                    include_project_null_episode: true,
                });
                const processedLatest = Array.isArray(latest) ? latest.map(item => {
                    if (item.type === 'environment' && (item.name === '封面海报' || item.name_en === 'Cover Poster')) {
                        return { ...item, type: 'poster' };
                    }
                    return item;
                }) : [];
                setAllEntities(processedLatest);
            }

            const report = formatAiEntityCreateReport(importReport || {});
            const imported = importReport?.importedSubjectCounts || {};
            const importedTotal = Number(imported.character || 0) + Number(imported.prop || 0) + Number(imported.environment || 0) + Number(imported.poster || 0);
            const skippedItems = Array.isArray(importReport?.skippedSubjectItems) ? importReport.skippedSubjectItems : [];

            if (projectId) {
                try {
                    const auditPayload = {
                        action: 'AI_ENTITY_IMPORT',
                        details: JSON.stringify({
                            source: 'subject_library_manual_entity_design',
                            project_id: projectId,
                            episode_id: currentEpisode?.id || null,
                            imported_counts: imported,
                            imported_total: importedTotal,
                            skipped_total: skippedItems.length,
                            skipped_reused: skippedItems
                                .filter((item) => String(item?.reason || '').trim().toLowerCase() === 'exists')
                                .slice(0, 100)
                                .map((item) => ({
                                    type: item?.type || null,
                                    name: item?.name || null,
                                    reason: item?.reason || null,
                                    reused_entity_id: item?.reusedEntityId || null,
                                    reused_entity_name: item?.reusedEntityName || null,
                                    reused_image_url: item?.reusedImageUrl || null,
                                    reused_dependency_policy: item?.reusedDependencyPolicy || null,
                                })),
                        }),
                    };
                    await recordSystemLogAction(auditPayload);
                } catch (e) {
                    onLog?.(t('导入审计日志写入失败（不影响导入结果）。', 'Import audit log write failed (import result unchanged).'), 'warning');
                }
            }

            setAiEntityCreateReport(report.details);
            showSubjectNotification(report.summary, importedTotal > 0 ? 'success' : 'warning');
            onLog?.(report.details, importedTotal > 0 ? 'success' : 'warning');
        } catch (error) {
            const message = error?.response?.data?.detail || error?.message || String(error);
            const reportText = t(`AI 新增实体失败：${message}`, `AI entity creation failed: ${message}`);
            setAiEntityCreateReport(reportText);
            showSubjectNotification(reportText, 'error');
            onLog?.(reportText, 'error');
        } finally {
            setIsAiEntityCreating(false);
        }
    }, [
        aiEntityCreateForm,
        allEntities,
        buildManualSubjectIndexInput,
        currentEpisode?.id,
        fetchEntityDesignSystemPrompt,
        importSubjectsJsonDirectly,
        isAiReuseEntityAllowed,
        normalizeAiEntityType,
        onImportText,
        onLog,
        projectId,
        showSubjectNotification,
        formatAiEntityCreateReport,
        t,
    ]);

    const forceClearSubjectImageJob = useCallback(async (entityId, payload, reason) => {
        const stableEntityId = String(entityId || payload?.ownerEntityId || '').trim();
        const stableJobId = String(payload?.jobId || '').trim();
        const ownerLabel = describeSubjectJobOwner(payload, stableEntityId);
        const reasonText = String(reason || 'forced clear').trim();

        if (stableJobId) {
            try {
                await stopGenerationJob('image', stableJobId, { force: true });
            } catch {
                // Best effort stop.
            }
            try {
                await deleteGenerationJob('image', stableJobId);
            } catch {
                // Best effort delete.
            }
        }

        updateSubjectImageJobsAndStorage((prev) => {
            const next = { ...(prev || {}) };
            delete next[stableEntityId];
            return next;
        });
        setStoppingSubjectImageJobs((prev) => {
            const next = { ...(prev || {}) };
            delete next[stableEntityId];
            return next;
        });

        if (onLog) {
            onLog(
                t(
                    `已强制清理主体任务：${ownerLabel}，原因：${reasonText}`,
                    `Subject job force-cleared: ${ownerLabel}. Reason: ${reasonText}`
                ),
                'warning'
            );
        }
    }, [deleteGenerationJob, describeSubjectJobOwner, onLog, stopGenerationJob, t]);

    const setLocalSubjectImageJobState = useCallback((entityId, patch = {}) => {
        const stableEntityId = String(entityId || '').trim();
        if (!stableEntityId) return;

        updateSubjectImageJobsAndStorage(prev => ({
            ...(prev || {}),
            [stableEntityId]: {
                ...(prev?.[stableEntityId] || {}),
                ...patch,
            },
        }));
    }, []);

    const clearLocalSubjectImageJobState = useCallback((entityId) => {
        const stableEntityId = String(entityId || '').trim();
        if (!stableEntityId) return;

        updateSubjectImageJobsAndStorage(prev => {
            const next = { ...(prev || {}) };
            delete next[stableEntityId];
            return next;
        });
        setStoppingSubjectImageJobs(prev => {
            const next = { ...(prev || {}) };
            delete next[stableEntityId];
            return next;
        });
    }, []);

    const shouldLogSubjectJobTerminal = useCallback((jobId, outcome) => {
        const stableJobId = String(jobId || '').trim();
        const stableOutcome = String(outcome || '').trim().toLowerCase();
        if (!stableJobId || !stableOutcome) return true;
        const dedupeKey = `${stableJobId}:${stableOutcome}`;
        if (subjectImageJobTerminalLogRef.current.has(dedupeKey)) {
            return false;
        }
        subjectImageJobTerminalLogRef.current.add(dedupeKey);
        return true;
    }, []);

    const isSubjectBatchStopSignal = useCallback((error) => {
        return String(error?.message || '').trim() === '__subject_batch_stop__';
    }, []);

    const trackSubjectBatchImageJob = useCallback((kind, entity, jobId) => {
        const stableJobId = String(jobId || '').trim();
        const stableEntityId = String(entity?.id || '').trim();
        if (!stableJobId || !stableEntityId) return;
        const previousStableImageUrl = String(entity?.image_url || '').trim();

        const targetMap = kind === 'reconstruct'
            ? subjectBatchReconstructActiveJobsRef.current
            : subjectBatchGenerateActiveJobsRef.current;

        targetMap.set(stableEntityId, stableJobId);
        updateSubjectImageJobsAndStorage(prev => ({
            ...(prev || {}),
            [stableEntityId]: {
                ...(prev?.[stableEntityId] || {}),
                jobId: stableJobId,
                status: 'queued',
                startedAt: Date.now(),
                entityName: entity?.name || entity?.name_en || stableEntityId,
                ...buildSubjectJobMeta(stableEntityId, kind, { previousStableImageUrl }),
            },
        }));
    }, [buildSubjectJobMeta]);

    const untrackSubjectBatchImageJob = useCallback((kind, entityId) => {
        const stableEntityId = String(entityId || '').trim();
        if (!stableEntityId) return;
        const targetMap = kind === 'reconstruct'
            ? subjectBatchReconstructActiveJobsRef.current
            : subjectBatchGenerateActiveJobsRef.current;
        targetMap.delete(stableEntityId);
    }, []);

    const forceStopTrackedSubjectBatchImageJobs = useCallback(async (kind) => {
        const targetMap = kind === 'reconstruct'
            ? subjectBatchReconstructActiveJobsRef.current
            : subjectBatchGenerateActiveJobsRef.current;
        const entries = Array.from(targetMap.entries());
        targetMap.clear();
        if (entries.length === 0) return 0;

        await Promise.allSettled(entries.map(async ([, jobId]) => {
            const stableJobId = String(jobId || '').trim();
            if (!stableJobId) return;
            await stopGenerationJob('image', stableJobId, { force: true });
        }));

        updateSubjectImageJobsAndStorage(prev => {
            const next = { ...(prev || {}) };
            entries.forEach(([entityId]) => {
                delete next[String(entityId)];
            });
            return next;
        });

        return entries.length;
    }, [stopGenerationJob]);

    const clearPendingSubjectBatchImagePlaceholders = useCallback(() => {
        updateSubjectImageJobsAndStorage(prev => {
            const next = { ...(prev || {}) };
            let changed = false;

            Object.entries(next).forEach(([entityId, job]) => {
                const stableJobId = String(job?.jobId || '').trim();
                const status = String(job?.status || '').trim().toLowerCase();
                if (stableJobId) {
                    return;
                }
                if (status === 'queued' || status === 'running' || status === 'persisting') {
                    delete next[entityId];
                    changed = true;
                }
            });

            return changed ? next : prev;
        });
        setStoppingSubjectImageJobs(prev => {
            const next = { ...(prev || {}) };
            let changed = false;
            Object.keys(next).forEach((entityId) => {
                const stableEntityId = String(entityId || '').trim();
                if (!stableEntityId) return;
                delete next[stableEntityId];
                changed = true;
            });
            return changed ? next : prev;
        });
    }, []);

    const normalizeSubjectImageJobs = useCallback((raw) => {
        if (!raw || typeof raw !== 'object') return {};
        const now = Date.now();
        const cleaned = {};
        Object.entries(raw).forEach(([entityId, value]) => {
            const stableEntityId = String(entityId || '').trim();
            const jobId = String(value?.jobId || '').trim();
            const startedAt = Number(value?.startedAt || 0) || now;
            if (!stableEntityId || !jobId) return;
            if (value?.jobKind === 'layout' || jobId.startsWith('layout:')) return;
            if ((now - startedAt) > SUBJECT_IMAGE_JOB_TTL_MS) return;
            const jobKind = value?.jobKind === 'reconstruct' ? 'reconstruct' : 'generate';
            cleaned[stableEntityId] = {
                jobId,
                startedAt,
                entityName: String(value?.entityName || '').trim(),
                status: String(value?.status || '').trim(),
                ...buildSubjectJobMeta(stableEntityId, jobKind, value),
            };
        });
        return cleaned;
    }, [SUBJECT_IMAGE_JOB_TTL_MS, buildSubjectJobMeta]);

    const readSubjectImageJobsStorage = useCallback(() => {
        if (!subjectImageJobStorageKey) return {};
        try {
            const raw = localStorage.getItem(subjectImageJobStorageKey);
            if (!raw) return {};
            return normalizeSubjectImageJobs(JSON.parse(raw));
        } catch {
            return {};
        }
    }, [normalizeSubjectImageJobs, subjectImageJobStorageKey]);

    const writeSubjectImageJobsStorage = useCallback((jobs) => {
        if (!subjectImageJobStorageKey) return;
        try {
            const normalized = normalizeSubjectImageJobs(jobs);
            if (Object.keys(normalized).length === 0) {
                localStorage.removeItem(subjectImageJobStorageKey);
                return;
            }
            localStorage.setItem(subjectImageJobStorageKey, JSON.stringify(normalized));
        } catch {
            // ignore storage failures
        }
    }, [normalizeSubjectImageJobs, subjectImageJobStorageKey]);

    const updateSubjectImageJobsAndStorage = useCallback((updater) => {
        setSubjectImageJobs(prev => {
            const next = typeof updater === 'function' ? updater(prev) : { ...prev, ...updater };
            writeSubjectImageJobsStorage(next);
            return next;
        });
        // Run against local storage immediately to ensure state persists after component unmounts
        if (!subjectImageJobStorageKey) return;
        try {
            const raw = localStorage.getItem(subjectImageJobStorageKey);
            let current = {};
            if (raw) {
                current = JSON.parse(raw);
            }
            const next = typeof updater === 'function' ? updater(current) : { ...current, ...updater };
            writeSubjectImageJobsStorage(next);
        } catch {
            // ignore
        }
    }, [setSubjectImageJobs, subjectImageJobStorageKey, writeSubjectImageJobsStorage]);

    useEffect(() => {
        if (!window?.localStorage) return;
        try {
            if (window.localStorage.getItem(IMAGE_JOB_CACHE_PURGE_MARKER_KEY) === '1') return;

            const imageJobPrefixes = [
                'aistory.subjectImageJobs.',
                'aistory.shotImageJobs.',
                'aistory.shotVideoJobs.',
                'aistory.shotGenerationState.',
            ];

            const keysToRemove = [];
            for (let index = 0; index < window.localStorage.length; index += 1) {
                const key = String(window.localStorage.key(index) || '');
                if (!key) continue;
                if (key === SUBJECT_BATCH_RUNTIME_STORAGE_KEY || imageJobPrefixes.some((prefix) => key.startsWith(prefix))) {
                    keysToRemove.push(key);
                }
            }

            keysToRemove.forEach((key) => {
                window.localStorage.removeItem(key);
            });
            window.localStorage.setItem(IMAGE_JOB_CACHE_PURGE_MARKER_KEY, '1');
        } catch {
            // ignore storage failures
        }

        subjectBatchGenerateActiveJobsRef.current.clear();
        subjectBatchReconstructActiveJobsRef.current.clear();
        if (window.__AISTORY_SUBJECT_BATCH_RUNTIME__) {
            window.__AISTORY_SUBJECT_BATCH_RUNTIME__.generate = createSubjectBatchTaskState();
            window.__AISTORY_SUBJECT_BATCH_RUNTIME__.analyze = createSubjectBatchTaskState();
            window.__AISTORY_SUBJECT_BATCH_RUNTIME__.reconstruct = createSubjectBatchTaskState();
            emitSubjectBatchRuntime();
        }
        updateSubjectImageJobsAndStorage({});
        setStoppingSubjectImageJobs({});
    }, [createSubjectBatchTaskState, emitSubjectBatchRuntime]);

    const resolvedPromptSubmitLang = useMemo(() => {
        return 'cn';
    }, []);

    const effectivePromptSubmitLang = useMemo(() => {
        return 'cn';
    }, []);

    const promptLangText = useCallback((lang) => {
        return lang === 'cn' ? t('中文', 'Chinese') : t('英文', 'English');
    }, [t]);

    const promptLangPrefText = useCallback((pref) => {
        if (pref === 'cn') return t('中文', 'Chinese');
        if (pref === 'auto') return t('跟随界面语言', 'Follow UI');
        return t('英文', 'English');
    }, [t]);

    const getSubjectImageJobEntry = useCallback((entityOrId) => {
        const stableEntityId = String(entityOrId?.id || entityOrId || '').trim();
        if (!stableEntityId) return null;
        return subjectImageJobs[stableEntityId] || null;
    }, [subjectImageJobs]);

    const isSubjectImageActionLocked = useCallback((entityOrId) => {
        const stableEntityId = String(entityOrId?.id || entityOrId || '').trim();
        if (!stableEntityId) return false;
        return Boolean(subjectImageJobs[stableEntityId] || stoppingSubjectImageJobs[stableEntityId]);
    }, [stoppingSubjectImageJobs, subjectImageJobs]);

    const notifySubjectImageActionLocked = useCallback((entityOrId) => {
        const stableEntityId = String(entityOrId?.id || entityOrId || '').trim();
        const entityName = String(entityOrId?.name || entityOrId?.name_en || stableEntityId).trim() || stableEntityId;
        const message = t(
            `主体图片任务运行中，暂时不能更换或移除图片：${entityName}`,
            `Subject image job is running. Image changes are temporarily disabled: ${entityName}`
        );
        showSubjectNotification(message, 'warning');
        onLog?.(message, 'warning');
    }, [onLog, showSubjectNotification, t]);

    const getResolvedEntityGlobalStyleText = useCallback(() => {
        const info = currentEpisode?.episode_info?.e_global_info;
        const projectInfo = project?.global_info;
        return String(
            info?.Global_Style
            || info?.global_style
            || projectInfo?.Global_Style
            || projectInfo?.global_style
            || ''
        ).trim();
    }, [currentEpisode?.episode_info?.e_global_info, project?.global_info]);

    const prependEntityGlobalStyleToPromptHead = useCallback((text, options = {}) => {
        const rawText = String(text || '').trim();
        if (!rawText) return rawText;

        const { injectIfMissing = true } = options || {};
        const globalStyle = getResolvedEntityGlobalStyleText();
        if (!globalStyle) return rawText;

        const tokenPattern = /[\[【]\s*(global style|global_style)\s*[\]】]/ig;
        const replaced = rawText.replace(tokenPattern, `[Global Style](${globalStyle})`);
        if (replaced !== rawText) return replaced;
        if (!injectIfMissing) return rawText;

        if (/\[Global Style\]\s*\(/i.test(rawText)) return rawText;
        if (rawText.toLowerCase().startsWith(globalStyle.toLowerCase())) return rawText;

        return `[Global Style](${globalStyle}). ${rawText}`;
    }, [getResolvedEntityGlobalStyleText]);

    const episodeInfoWithoutProjectStyle = (episodeInfo) => {
        const source = episodeInfo && typeof episodeInfo === 'object' ? episodeInfo : {};
        const nested = source.e_global_info && typeof source.e_global_info === 'object'
            ? source.e_global_info
            : null;
        return {
            ...source,
            'Global Style': '',
            Global_Style: '',
            ...(nested ? {
                e_global_info: {
                    ...nested,
                    'Global Style': '',
                    Global_Style: '',
                },
            } : {}),
        };
    };

    useEffect(() => {
        const syncPromptSubmitLangPref = () => {
            setPromptSubmitLangPref(getPromptSubmitLanguagePreference());
        };

        syncPromptSubmitLangPref();
        window.addEventListener('storage', syncPromptSubmitLangPref);
        window.addEventListener('focus', syncPromptSubmitLangPref);
        return () => {
            window.removeEventListener('storage', syncPromptSubmitLangPref);
            window.removeEventListener('focus', syncPromptSubmitLangPref);
        };
    }, []);

    const getEntityPromptByLang = useCallback((entity, lang) => {
        if (!entity) return '';
        if (lang === 'cn') {
            return String(entity.generation_prompt_cn || entity.generation_prompt_en || '').trim();
        }
        return String(entity.generation_prompt_en || entity.generation_prompt_cn || '').trim();
    }, []);

    const buildProcessedEntityPrompt = useCallback((entity, lang) => {
        if (!entity) return '';

        let rawPrompt = getEntityPromptByLang(entity, lang);
        if (!rawPrompt && entity.description) {
            const match = entity.description.match(/Prompt:\s*(.*)/);
            if (match && match[1]) {
                rawPrompt = match[1].trim();
            }
        }

        const epInfo = currentEpisode?.episode_info || {};
        const derivedEnvironment = omitsProjectStyleInjection(entity);
        let processed = processPrompt(rawPrompt, derivedEnvironment ? episodeInfoWithoutProjectStyle(epInfo) : epInfo, allEntities) || '';
        if (derivedEnvironment) return stripProjectStyleInjection(processed);
        const infoSource = epInfo.e_global_info || epInfo;
        const suffixes = [
            infoSource?.type,
            infoSource?.lighting,
            infoSource?.tech_params?.visual_standard?.quality,
        ].filter(Boolean);
        if (suffixes.length > 0) {
            processed += (processed ? ', ' : '') + suffixes.join(', ');
        }

        return prependEntityGlobalStyleToPromptHead(processed, { injectIfMissing: true });
    }, [allEntities, currentEpisode?.episode_info, getEntityPromptByLang, prependEntityGlobalStyleToPromptHead]);

    const applySubjectEntityImageLocally = useCallback((entityId, imageUrl) => {
        const stableEntityId = String(entityId || '').trim();
        const stableImageUrl = String(imageUrl || '').trim();
        if (!stableEntityId || !stableImageUrl || !isMountedRef.current) return;

        // Clear both the Set and timestamp map so SafeImage will attempt load again
        // even if a speculative preload briefly 404'd during OSS propagation.
        // Do not rememberWarmMediaUrl here — wait for SafeImage onLoad so we don't flash
        // a "loaded" empty frame while the object is still propagating.
        clearBrokenMediaUrl(stableImageUrl);
        recentlyCompletedSubjectImageUrlsRef.current = {
            ...(recentlyCompletedSubjectImageUrlsRef.current || {}),
            [stableEntityId]: {
                imageUrl: stableImageUrl,
                updatedAt: Date.now(),
            },
        };

        setAllEntities(prev => prev.map(item => String(item?.id) === stableEntityId ? { ...item, image_url: stableImageUrl } : item));
        setEntities(prev => prev.map(item => String(item?.id) === stableEntityId ? { ...item, image_url: stableImageUrl } : item));
        setViewingEntity(prev => (String(prev?.id || '') === stableEntityId ? { ...prev, image_url: stableImageUrl } : prev));
        setSelectedEntity(prev => (String(prev?.id || '') === stableEntityId ? { ...prev, image_url: stableImageUrl } : prev));
        // Do not auto-close the image picker — callers decide (reuse / upload / generate).
    }, []);

    // Freshly generated subject images can briefly 404 while the provider's OSS object propagates,
    // even though the generation job already reports success. Any SafeImage instance that fails
    // once without retrying permanently marks the URL "broken" in the shared cache (editorHelpers'
    // brokenMediaUrls), which then blocks every other place rendering that same URL (main grid card,
    // detail modal, dependency thumbnails) until a full page reload. Gate a long retry window on
    // recency so all of these renders stay resilient instead of just the primary card.
    const getSubjectImageRetryProps = useCallback((entityId, imageUrl) => {
        const stableEntityId = String(entityId || '').trim();
        const stableImageUrl = String(imageUrl || '').trim();
        const recentImage = recentlyCompletedSubjectImageUrlsRef.current?.[stableEntityId] || null;
        const recentImageUrl = String(recentImage?.imageUrl || '').trim();
        const recentUpdatedAt = Number(recentImage?.updatedAt || 0) || 0;
        const isRecent = Boolean(
            stableImageUrl
            && recentImageUrl
            && stableImageUrl === recentImageUrl
            && recentUpdatedAt > 0
            && (Date.now() - recentUpdatedAt) < RECENT_SUBJECT_IMAGE_URL_TTL_MS
        );
        return isRecent
            ? { retryOnError: true, retryDelays: [800, 1800, 3500, 6500, 10000] }
            : { retryOnError: false };
    }, [RECENT_SUBJECT_IMAGE_URL_TTL_MS]);

    const clearSubjectEntityImageLocally = useCallback((entityId) => {
        const stableEntityId = String(entityId || '').trim();
        if (!stableEntityId || !isMountedRef.current) return;

        const applyClear = (item) => (String(item?.id || '') === stableEntityId ? { ...item, image_url: null } : item);
        setAllEntities(prev => prev.map(applyClear));
        setEntities(prev => prev.map(applyClear));
        setViewingEntity(prev => (String(prev?.id || '') === stableEntityId ? { ...prev, image_url: null } : prev));
        setSelectedEntity(prev => (String(prev?.id || '') === stableEntityId ? { ...prev, image_url: null } : prev));
        if (showImageModal && String(selectedEntity?.id || '') === stableEntityId) {
            setShowImageModal(false);
        }
    }, [selectedEntity?.id, showImageModal]);

    const refreshPersistedSubjectEntityImage = useCallback(async (entityId) => {
        const stableEntityId = String(entityId || '').trim();
        if (!projectId || !stableEntityId) return '';

        const latestEntities = await fetchEntities(projectId, {
            include_project_null_episode: true,
        });
        const latestEntity = (Array.isArray(latestEntities) ? latestEntities : []).find((item) => String(item?.id || '') === stableEntityId);
        const recoveredUrl = String(latestEntity?.image_url || '').trim();
        if (!recoveredUrl || entityImageNeedsOssPersist({ ...latestEntity, image_url: recoveredUrl })) {
            return '';
        }

        applySubjectEntityImageLocally(stableEntityId, recoveredUrl);
        return recoveredUrl;
    }, [applySubjectEntityImageLocally, entityImageNeedsOssPersist, fetchEntities, projectId]);

    const handlePersistEntityImageToOss = useCallback(async (entityLike) => {
        const entityId = String(entityLike?.id || '').trim();
        const sourceUrl = String(entityLike?.image_url || '').trim();
        if (!entityId || !sourceUrl) {
            showSubjectNotification(t('当前主体没有可补传的图片地址。', 'No image URL available to persist.'), 'warning');
            return false;
        }
        if (!entityImageNeedsOssPersist(entityLike)) {
            showSubjectNotification(t('当前图片已是稳定存储地址。', 'Current image URL is already durable.'), 'info');
            return true;
        }

        setEntityOssPersistBusy((prev) => ({ ...prev, [entityId]: true }));
        onLog?.(t('正在补传主体图片到 OSS...', 'Uploading entity image to OSS...'), 'info');
        try {
            const result = await persistEntityMedia(entityId, { source_url: sourceUrl });
            const persistedUrl = String(result?.persisted_url || result?.entity?.image_url || '').trim();
            const mergedEntity = {
                ...entityLike,
                image_url: persistedUrl,
                custom_attributes: result?.entity?.custom_attributes ?? entityLike?.custom_attributes,
            };
            if (!persistedUrl || entityImageNeedsOssPersist(mergedEntity)) {
                throw new Error(t('补传后仍未获得稳定存储地址，请稍后重试。', 'Persisted URL is still not durable; please retry later.'));
            }

            await updateEntity(Number(entityId), { image_url: persistedUrl });
            applySubjectEntityImageLocally(entityId, persistedUrl);
            setViewingEntity((prev) => (
                prev && String(prev.id) === entityId
                    ? { ...prev, image_url: persistedUrl, custom_attributes: result?.entity?.custom_attributes ?? prev.custom_attributes }
                    : prev
            ));
            onLog?.(t('主体图片已成功补传到 OSS。', 'Entity image uploaded to OSS successfully.'), 'success');
            showSubjectNotification(t('主体图片已成功补传到 OSS。', 'Entity image uploaded to OSS successfully.'), 'success');
            return true;
        } catch (err) {
            const detail = err?.response?.data?.detail || err?.message || t('未知错误', 'unknown error');
            onLog?.(`${t('主体图片补传 OSS 失败', 'Entity image OSS upload failed')}: ${detail}`, 'error');
            showSubjectNotification(`${t('主体图片补传 OSS 失败', 'Entity image OSS upload failed')}: ${detail}`, 'error');
            return false;
        } finally {
            setEntityOssPersistBusy((prev) => {
                const next = { ...prev };
                delete next[entityId];
                return next;
            });
        }
    }, [applySubjectEntityImageLocally, onLog, showSubjectNotification, t]);

    const awaitPersistedSubjectEntityImage = useCallback(async (entityId, options = {}) => {
        const stableEntityId = String(entityId || '').trim();
        if (!stableEntityId) return '';

        const initialUrl = String(options?.initialUrl || '').trim();
        if (initialUrl && !isEphemeralProviderMediaUrl(initialUrl)) {
            return initialUrl;
        }

        const timeoutMsRaw = Number(options?.timeoutMs || 0) || 0;
        const intervalMsRaw = Number(options?.intervalMs || 0) || 0;
        const timeoutMs = Math.max(3000, timeoutMsRaw || 120000);
        const intervalMs = Math.max(1000, intervalMsRaw || 2500);
        const entityLabel = String(options?.entityName || stableEntityId).trim() || stableEntityId;
        const tempFilename = getTempMediaFilenameFromUrl(options?.initialUrl);
        const tempFileLabel = tempFilename ? `（临时文件：${tempFilename}）` : '';
        const deadline = Date.now() + timeoutMs;

        let recoveredUrl = '';
        while (Date.now() < deadline) {
            try {
                recoveredUrl = await refreshPersistedSubjectEntityImage(stableEntityId);
            } catch (refreshErr) {
                console.warn('Failed to refresh persisted subject entity image', refreshErr);
            }
            if (recoveredUrl) {
                return recoveredUrl;
            }
            await new Promise((resolve) => setTimeout(resolve, intervalMs));
        }

        if (onLog) {
            onLog(
                t(
                    `等待主体稳定图片地址超时：${entityLabel}${tempFileLabel}`,
                    `Timed out waiting for durable subject image URL: ${entityLabel}${tempFileLabel}`
                ),
                'warning'
            );
        }
        return '';
    }, [getTempMediaFilenameFromUrl, isEphemeralProviderMediaUrl, onLog, refreshPersistedSubjectEntityImage, t]);

    const applyGenerateBatchState = useCallback((running, progress) => {
        if (!isMountedRef.current) return;
        setIsBatchGeneratingEntities(Boolean(running));
        setBatchEntityProgress(progress || null);
    }, []);

    const applyAnalyzeBatchState = useCallback((running, progress) => {
        if (!isMountedRef.current) return;
        setIsBatchAnalyzingEntities(Boolean(running));
        setBatchAnalyzeProgress(progress || null);
    }, []);

    const applyReconstructBatchState = useCallback((running, progress) => {
        if (!isMountedRef.current) return;
        setIsBatchReconstructingEntities(Boolean(running));
        setBatchReconstructProgress(progress || null);
    }, []);

    const updateGenerateBatchRuntimeState = useCallback((running, progress) => {
        updateSubjectBatchTask('generate', {
            running: Boolean(running),
            progress: progress || null,
            scopeKey: subjectBatchScopeKey,
        });
        applyGenerateBatchState(running, progress);
    }, [applyGenerateBatchState, subjectBatchScopeKey]);

    const updateAnalyzeBatchRuntimeState = useCallback((running, progress) => {
        updateSubjectBatchTask('analyze', {
            running: Boolean(running),
            progress: progress || null,
            scopeKey: subjectBatchScopeKey,
        });
        applyAnalyzeBatchState(running, progress);
    }, [applyAnalyzeBatchState, subjectBatchScopeKey]);

    const updateReconstructBatchRuntimeState = useCallback((running, progress) => {
        updateSubjectBatchTask('reconstruct', {
            running: Boolean(running),
            progress: progress || null,
            scopeKey: subjectBatchScopeKey,
        });
        applyReconstructBatchState(running, progress);
    }, [applyReconstructBatchState, subjectBatchScopeKey]);

    const hasSubjectBatchJobState = useCallback((jobKind) => {
        const stableJobKind = String(jobKind || '').trim();
        if (!stableJobKind) return false;

        return Object.values(subjectImageJobs || {}).some((job) => {
            if (!job || typeof job !== 'object') return false;
            const currentJobKind = String(job?.jobKind || 'generate').trim();
            return currentJobKind === stableJobKind;
        });
    }, [subjectImageJobs]);

    const clearSubjectBatchRuntimeUi = useCallback((task) => {
        const stableTask = String(task || '').trim();
        if (stableTask === 'generate') {
            updateGenerateBatchRuntimeState(false, null);
            setIsStoppingBatchGenerateEntities(false);
            return;
        }
        if (stableTask === 'analyze') {
            updateAnalyzeBatchRuntimeState(false, null);
            return;
        }
        if (stableTask === 'reconstruct') {
            updateReconstructBatchRuntimeState(false, null);
        }
    }, [updateAnalyzeBatchRuntimeState, updateGenerateBatchRuntimeState, updateReconstructBatchRuntimeState]);

    const tryHealSubjectBatchRuntime = useCallback((options = {}) => {
        const {
            task,
            uiRunning,
            sessionRef,
            activeJobsRef,
            jobKind,
            stopRequestedRef,
            snapshot = null,
            staleMs = 0,
            allowSessionReset = false,
        } = options;

        const stableTask = String(task || '').trim();
        if (!stableTask || !uiRunning) return false;

        if (!allowSessionReset && String(sessionRef?.current || '').trim()) {
            return false;
        }

        if (activeJobsRef?.current?.size > 0) {
            return false;
        }

        if (jobKind && hasSubjectBatchJobState(jobKind)) {
            return false;
        }

        if (staleMs > 0) {
            const taskState = snapshot?.[stableTask] || createSubjectBatchTaskState();
            const updatedAt = Number(taskState?.updatedAt || 0) || 0;
            if (!taskState?.running) return false;
            if (updatedAt <= 0 || (Date.now() - updatedAt) <= staleMs) {
                return false;
            }
        }

        // Guard: if the global runtime object still shows this task as recently
        // running, do NOT heal — the batch loop is still alive in a background
        // closure even though the component remounted with fresh refs.
        const globalTaskState = subjectBatchRuntime?.[stableTask];
        if (globalTaskState?.running) {
            const globalUpdatedAt = Number(globalTaskState?.updatedAt || 0) || 0;
            if (globalUpdatedAt > 0 && (Date.now() - globalUpdatedAt) < SUBJECT_BATCH_RUNTIME_STALE_MS) {
                return false;
            }
        }

        if (sessionRef) {
            sessionRef.current = '';
        }
        if (stopRequestedRef) {
            stopRequestedRef.current = false;
        }

        clearSubjectBatchRuntimeUi(stableTask);
        return true;
    }, [clearSubjectBatchRuntimeUi, createSubjectBatchTaskState, hasSubjectBatchJobState, subjectBatchRuntime]);

    useEffect(() => {
        isMountedRef.current = true;
        return () => {
            isMountedRef.current = false;
        };
    }, []);

    useEffect(() => {
        const applySnapshot = (snapshot) => {
            const generateTask = snapshot?.generate || createSubjectBatchTaskState();
            const analyzeTask = snapshot?.analyze || createSubjectBatchTaskState();
            const reconstructTask = snapshot?.reconstruct || createSubjectBatchTaskState();

            if (generateTask.scopeKey === subjectBatchScopeKey && generateTask.running) {
                applyGenerateBatchState(true, generateTask.progress || null);
            } else {
                applyGenerateBatchState(false, null);
            }

            if (analyzeTask.scopeKey === subjectBatchScopeKey && analyzeTask.running) {
                applyAnalyzeBatchState(true, analyzeTask.progress || null);
            } else {
                applyAnalyzeBatchState(false, null);
            }

            if (reconstructTask.scopeKey === subjectBatchScopeKey && reconstructTask.running) {
                applyReconstructBatchState(true, reconstructTask.progress || null);
            } else {
                applyReconstructBatchState(false, null);
            }
        };

        applySnapshot(getSubjectBatchSnapshot());
        return subscribeSubjectBatchRuntime(applySnapshot);
    }, [applyAnalyzeBatchState, applyGenerateBatchState, applyReconstructBatchState, subjectBatchScopeKey]);

    useEffect(() => {
        tryHealSubjectBatchRuntime({
            task: 'generate',
            uiRunning: isBatchGeneratingEntities,
            sessionRef: subjectBatchGenerateSessionRef,
            activeJobsRef: subjectBatchGenerateActiveJobsRef,
            jobKind: 'generate',
            stopRequestedRef: subjectBatchGenerateStopRequestedRef,
        });
    }, [isBatchGeneratingEntities, tryHealSubjectBatchRuntime]);

    useEffect(() => {
        tryHealSubjectBatchRuntime({
            task: 'analyze',
            uiRunning: isBatchAnalyzingEntities,
            sessionRef: subjectBatchAnalyzeSessionRef,
            stopRequestedRef: subjectBatchAnalyzeStopRequestedRef,
        });
    }, [isBatchAnalyzingEntities, tryHealSubjectBatchRuntime]);

    useEffect(() => {
        tryHealSubjectBatchRuntime({
            task: 'reconstruct',
            uiRunning: isBatchReconstructingEntities,
            sessionRef: subjectBatchReconstructSessionRef,
            activeJobsRef: subjectBatchReconstructActiveJobsRef,
            jobKind: 'reconstruct',
            stopRequestedRef: subjectBatchReconstructStopRequestedRef,
        });
    }, [isBatchReconstructingEntities, tryHealSubjectBatchRuntime]);

    useEffect(() => {
        const hasTopLevelBatchUi = isBatchGeneratingEntities || isBatchAnalyzingEntities || isBatchReconstructingEntities;
        if (!hasTopLevelBatchUi) return;

        const timer = window.setInterval(() => {
            const snapshot = getSubjectBatchSnapshot();
            tryHealSubjectBatchRuntime({
                task: 'generate',
                uiRunning: isBatchGeneratingEntities,
                sessionRef: subjectBatchGenerateSessionRef,
                activeJobsRef: subjectBatchGenerateActiveJobsRef,
                jobKind: 'generate',
                stopRequestedRef: subjectBatchGenerateStopRequestedRef,
                snapshot,
                staleMs: SUBJECT_BATCH_RUNTIME_STALE_MS,
                allowSessionReset: true,
            });

            tryHealSubjectBatchRuntime({
                task: 'analyze',
                uiRunning: isBatchAnalyzingEntities,
                sessionRef: subjectBatchAnalyzeSessionRef,
                stopRequestedRef: subjectBatchAnalyzeStopRequestedRef,
                snapshot,
                staleMs: SUBJECT_BATCH_RUNTIME_STALE_MS,
                allowSessionReset: true,
            });

            tryHealSubjectBatchRuntime({
                task: 'reconstruct',
                uiRunning: isBatchReconstructingEntities,
                sessionRef: subjectBatchReconstructSessionRef,
                activeJobsRef: subjectBatchReconstructActiveJobsRef,
                jobKind: 'reconstruct',
                stopRequestedRef: subjectBatchReconstructStopRequestedRef,
                snapshot,
                staleMs: SUBJECT_BATCH_RUNTIME_STALE_MS,
                allowSessionReset: true,
            });
        }, SUBJECT_BATCH_WATCHDOG_INTERVAL_MS);

        return () => {
            window.clearInterval(timer);
        };
    }, [
        getSubjectBatchSnapshot,
        isBatchAnalyzingEntities,
        isBatchGeneratingEntities,
        isBatchReconstructingEntities,
        tryHealSubjectBatchRuntime,
    ]);

    useEffect(() => {
        updateSubjectImageJobsAndStorage(readSubjectImageJobsStorage());
    }, [readSubjectImageJobsStorage]);

    useEffect(() => {
        writeSubjectImageJobsStorage(subjectImageJobs);
    }, [subjectImageJobs, writeSubjectImageJobsStorage]);

    useEffect(() => {
        subjectImageJobsRef.current = subjectImageJobs || {};
    }, [subjectImageJobs]);

    // Load Assets
    const loadAssets = useCallback(async (options = {}) => {
        setAssetsLoading(true);
        try {
            const parseAssetMeta = (asset) => {
                if (!asset || typeof asset !== 'object') return {};
                let meta = asset.meta_info;
                for (let i = 0; i < 3; i += 1) {
                    if (typeof meta !== 'string') break;
                    const text = meta.trim();
                    if (!text) {
                        meta = {};
                        break;
                    }
                    try {
                        meta = JSON.parse(text);
                    } catch {
                        break;
                    }
                }
                return meta && typeof meta === 'object' && !Array.isArray(meta) ? meta : {};
            };

            const isImageType = (value) => {
                const stable = String(value || '').trim().toLowerCase();
                if (!stable) return false;
                return stable === 'image'
                    || stable.includes('image')
                    || stable.includes('frame')
                    || stable.includes('photo');
            };

            const pageSize = 200;
            const maxPages = 25;
            const allRows = [];

            for (let page = 0; page < maxPages; page += 1) {
                const data = await fetchAssets({
                    project_id: projectId || undefined,
                    include_project_null_episode: true,
                    current_project_asset: 'all',
                    skip: page * pageSize,
                    limit: pageSize,
                });
                const rows = Array.isArray(data) ? data : [];
                if (!rows.length) break;
                allRows.push(...rows);
                if (rows.length < pageSize) break;
            }

            const uniqueById = new Map();
            allRows.forEach((row) => {
                const key = String(row?.id || '').trim();
                if (!key || uniqueById.has(key)) return;
                uniqueById.set(key, {
                    ...row,
                    meta_info: parseAssetMeta(row),
                });
            });

            const imageAssets = Array.from(uniqueById.values()).filter(
                (a) => isImageType(a?.type) && !a?.is_deleted
            );
            setAssets(imageAssets);

            const currentProjectKey = String(projectId || '').trim();
            if (!currentProjectKey) return imageAssets;

            const hasCurrentProjectAssets = imageAssets.some((asset) => {
                const meta = asset?.meta_info && typeof asset.meta_info === 'object' ? asset.meta_info : {};
                return String(meta.project_id || '').trim() === currentProjectKey;
            });
            if (hasCurrentProjectAssets) {
                setAssetProjectFilter(currentProjectKey);
            }
            return imageAssets;
        } catch (e) {
            console.error(e);
            return [];
        } finally {
            setAssetsLoading(false);
        }
    }, [projectId]);

    const refreshSubjectAssetsAfterImageCompletion = useCallback((entityId) => {
        [0, 1500, 4000, 8000].forEach((delayMs) => {
            window.setTimeout(() => {
                if (!isMountedRef.current) return;
                void loadAssets({ includeHistoricalEpisodeAssets: false });
                void loadEntitiesRef.current();
                if (entityId) {
                    void fetchSubjectGenerationHistory(entityId, { silent: delayMs > 0 });
                }
            }, delayMs);
        });
    }, [fetchSubjectGenerationHistory, loadAssets]);

    useEffect(() => {
        const trackedEntityIds = Array.from(new Set([
            String(selectedEntity?.id || '').trim(),
            String(viewingEntity?.id || '').trim(),
        ].filter(Boolean)));

        if (trackedEntityIds.length === 0) {
            subjectHistoryJobPresenceRef.current = {};
            return;
        }

        const prevPresence = subjectHistoryJobPresenceRef.current || {};
        const nextPresence = {};
        const refreshEntityIds = [];

        trackedEntityIds.forEach((entityId) => {
            const hasRunningJob = Boolean(subjectImageJobs?.[entityId]);
            nextPresence[entityId] = hasRunningJob;

            const hadRunningJob = Boolean(prevPresence[entityId]);
            if (hadRunningJob && !hasRunningJob) {
                refreshEntityIds.push(entityId);
            }
        });

        subjectHistoryJobPresenceRef.current = nextPresence;

        if (refreshEntityIds.length > 0) {
            refreshEntityIds.forEach((entityId) => {
                [0, 1500, 4000, 8000].forEach((delayMs) => {
                    window.setTimeout(() => {
                        void fetchSubjectGenerationHistory(entityId, { silent: delayMs > 0 });
                    }, delayMs);
                });
            });
        }
    }, [fetchSubjectGenerationHistory, selectedEntity?.id, subjectImageJobs, viewingEntity?.id]);

    // Restart the poll loop only when jobs are added/removed/replaced or enter persisting —
    // not on every lastPolledAt / statusFailureCount patch.
    const subjectImageJobWatchKey = useMemo(() => {
        return Object.entries(subjectImageJobs || {})
            .map(([entityId, job]) => {
                const status = String(job?.status || '').trim().toLowerCase();
                const persistFlag = status === 'persisting' ? 'p' : 'a';
                return `${entityId}:${String(job?.jobId || '')}:${persistFlag}`;
            })
            .sort()
            .join('|');
    }, [subjectImageJobs]);

    useEffect(() => {
        if (!subjectImageJobWatchKey) return;

        let disposed = false;
        const pollToken = subjectImageJobPollTokenRef.current + 1;
        subjectImageJobPollTokenRef.current = pollToken;

        const isActivePoll = () => !disposed && subjectImageJobPollTokenRef.current === pollToken;
        const getCurrentJobEntry = (entityId, expectedJobId = '') => {
            const stableEntityId = String(entityId || '').trim();
            if (!stableEntityId) return null;
            const currentEntry = subjectImageJobsRef.current?.[stableEntityId] || null;
            if (!currentEntry) return null;
            const stableExpectedJobId = String(expectedJobId || '').trim();
            if (!stableExpectedJobId) return currentEntry;
            return String(currentEntry?.jobId || '').trim() === stableExpectedJobId ? currentEntry : null;
        };

        const notifyMainEnvironmentImage = (entityId, imageUrl, previewUrl) => {
            const notify = onMainEnvironmentImageReadyRef.current;
            if (typeof notify !== 'function') return;
            void Promise.resolve(notify(entityId, imageUrl, previewUrl)).catch((error) => {
                console.warn('main environment quad crop failed', error);
            });
        };

        const pollOnce = async () => {
            if (disposed || subjectImageJobPollingRef.current) return;
            subjectImageJobPollingRef.current = true;
            try {
                const completed = [];
                const statusUpdates = {};
                const jobEntries = Object.entries(subjectImageJobsRef.current || {});
                if (jobEntries.length === 0 || !isActivePoll()) {
                    return;
                }
                for (const [entityId, job] of jobEntries) {
                    const jobId = String(job?.jobId || '').trim();
                    if (job?.jobKind === 'layout' || jobId.startsWith('layout:')) {
                        continue;
                    }
                    if (!jobId) {
                        const currentEntry = getCurrentJobEntry(entityId);
                        if (!currentEntry) {
                            continue;
                        }
                        // Batch generate intentionally stamps queued placeholders with an empty
                        // jobId until on_job_created / trackSubjectBatchImageJob fills it in.
                        // Do not treat those as orphans — that races the moment batch starts.
                        const localStatus = String(currentEntry?.status || job?.status || '').trim().toLowerCase();
                        if (localStatus === 'queued') {
                            continue;
                        }
                        // Another path may have filled jobId since we snapshot entries.
                        if (String(currentEntry?.jobId || '').trim()) {
                            continue;
                        }
                        // Orphan local markers (no backend job id) must not poll forever.
                        clearLocalSubjectImageJobState(entityId);
                        if (isActivePoll() && onLog) {
                            onLog(
                                t(
                                    `已清理无效主体任务标记（缺少任务 ID）：${job?.entityName || entityId}`,
                                    `Cleared invalid subject job marker (missing job id): ${job?.entityName || entityId}`
                                ),
                                'warning'
                            );
                        }
                        continue;
                    }

                    let statusResp = null;
                    try {
                        statusResp = await getImageGenerationJobStatus(jobId);
                    } catch (statusErr) {
                        const detail = String(statusErr?.response?.data?.detail || statusErr?.message || 'unknown error').trim();
                        const localStatus = String(job?.status || '').trim().toLowerCase();
                        const maxStatusFailures = localStatus === 'persisting'
                            ? SUBJECT_IMAGE_JOB_MAX_STATUS_FAILURES_PERSISTING
                            : SUBJECT_IMAGE_JOB_MAX_STATUS_FAILURES;
                        const nextFailureCount = Math.max(0, Number(job?.statusFailureCount || 0) || 0) + 1;
                        const startedAtMs = Number(job?.startedAt || 0) || 0;
                        const isNotFoundError = detail.toLowerCase().includes('not found');
                        const withinNotFoundGrace = Boolean(
                            isNotFoundError
                            && startedAtMs > 0
                            && (Date.now() - startedAtMs) < SUBJECT_IMAGE_JOB_STATUS_NOT_FOUND_GRACE_MS
                        );

                        if (withinNotFoundGrace) {
                            statusUpdates[String(entityId)] = {
                                statusFailureCount: nextFailureCount,
                                lastStatusError: detail,
                                lastPolledAt: Date.now(),
                            };
                            continue;
                        }

                        // Backend job is gone (reload / already deleted) — drop ghost local state.
                        // Do not keep "persisting" forever when there is no server task.
                        if (isNotFoundError) {
                            clearLocalSubjectImageJobState(entityId);
                            if (isActivePoll() && shouldLogSubjectJobTerminal(jobId, 'missing') && onLog) {
                                onLog(
                                    t(
                                        `服务端已无该主体任务，已清理本地状态：${job?.entityName || entityId}`,
                                        `Backend subject job no longer exists; cleared local state: ${job?.entityName || entityId}`
                                    ),
                                    'warning'
                                );
                            }
                            continue;
                        }

                        if (nextFailureCount >= maxStatusFailures) {
                            await forceClearSubjectImageJob(
                                entityId,
                                job,
                                `status polling failed ${nextFailureCount}/${maxStatusFailures}: ${detail}`
                            );
                        } else {
                            statusUpdates[String(entityId)] = {
                                statusFailureCount: nextFailureCount,
                                lastStatusError: detail,
                                lastPolledAt: Date.now(),
                            };
                            if (isActivePoll() && getCurrentJobEntry(entityId, jobId) && onLog) {
                                onLog(
                                    t(
                                        `主体任务状态查询失败（${nextFailureCount}/${maxStatusFailures}）：${job?.entityName || entityId} - ${detail}`,
                                        `Subject job status polling failed (${nextFailureCount}/${maxStatusFailures}): ${job?.entityName || entityId} - ${detail}`
                                    ),
                                    'warning'
                                );
                            }
                        }
                        continue;
                    }

                    const status = String(statusResp?.status || '').trim().toLowerCase();
                    const generatedUrl = extractImageJobResultUrl(statusResp);
                    if (generatedUrl) {
                        const currentJob = getCurrentJobEntry(entityId, jobId);
                        if (!currentJob) {
                            continue;
                        }
                        // Show the provider result immediately while OSS bind/persist catches up.
                        // Waiting for durable URL alone left cards blank/"Persisting" for many seconds.
                        if (!currentJob?.previewApplied) {
                            applySubjectEntityImageLocally(entityId, generatedUrl);
                        }
                        const canPersistGeneratedUrl = !isEphemeralProviderMediaUrl(generatedUrl);
                        if (canPersistGeneratedUrl) {
                            try {
                                await updateEntity(Number(entityId), { image_url: generatedUrl });
                            } catch {
                                // Best effort. We still wait for durable URL from fetchEntities.
                            }
                        }

                        let recoveredUrl = '';
                        try {
                            recoveredUrl = await refreshPersistedSubjectEntityImage(entityId);
                        } catch (refreshErr) {
                            console.warn('Failed to refresh entity after temporary image result URL', refreshErr);
                        }

                        if (recoveredUrl) {
                            if (getCurrentJobEntry(entityId, jobId)) {
                                clearLocalSubjectImageJobState(entityId);
                            }
                            if (isActivePoll() && shouldLogSubjectJobTerminal(jobId, 'success') && onLog) {
                                onLog(t(`主体生成完成：${job?.entityName || entityId}`, `Subject generation completed: ${job?.entityName || entityId}`), 'success');
                            }
                            refreshSubjectAssetsAfterImageCompletion(entityId);
                            notifyMainEnvironmentImage(entityId, recoveredUrl, generatedUrl);
                            continue;
                        }

                        const now = Date.now();
                        const persistWaitStartedAt = Number(job?.persistWaitStartedAt || 0) || now;
                        const lastPersistWaitLogAt = Number(job?.lastPersistWaitLogAt || 0) || 0;
                        const persistWaitElapsed = now - persistWaitStartedAt;

                        if (persistWaitElapsed >= SUBJECT_IMAGE_JOB_PERSIST_WAIT_MS) {
                            if (getCurrentJobEntry(entityId, jobId)) {
                                clearLocalSubjectImageJobState(entityId);
                            }
                            if (isActivePoll() && shouldLogSubjectJobTerminal(jobId, 'persist_timeout') && onLog) {
                                onLog(
                                    t(
                                        `主体任务已完成，但在等待稳定图片超时后仍未拿到可持久化地址：${job?.entityName || entityId}`,
                                        `Subject job finished, but no durable image URL was available before the persistence wait timed out: ${job?.entityName || entityId}`
                                    ),
                                    'warning'
                                );
                            }
                            continue;
                        }

                        if ((now - lastPersistWaitLogAt) >= SUBJECT_IMAGE_JOB_PERSIST_LOG_INTERVAL_MS && isActivePoll() && getCurrentJobEntry(entityId, jobId) && onLog) {
                            onLog(
                                t(
                                    `主体任务返回了临时图片地址，正在等待稳定图片入库：${job?.entityName || entityId}`,
                                    `Subject job returned a temporary image URL; waiting for durable image persistence: ${job?.entityName || entityId}`
                                ),
                                'process'
                            );
                        }

                        statusUpdates[String(entityId)] = {
                            status: 'persisting',
                            previewApplied: true,
                            lastPolledAt: now,
                            statusFailureCount: 0,
                            lastStatusError: '',
                            persistWaitStartedAt,
                            lastPersistWaitLogAt: (now - lastPersistWaitLogAt) >= SUBJECT_IMAGE_JOB_PERSIST_LOG_INTERVAL_MS ? now : lastPersistWaitLogAt,
                        };
                        continue;
                    }

                    if (status === 'queued' || status === 'running') {
                        if (!isActivePoll() || !getCurrentJobEntry(entityId, jobId)) {
                            continue;
                        }
                        // Prefer backend started_at (worker actually began). Fall back to local
                        // startedAt set at true submit — never queuedAt / deps-wait timestamps.
                        const backendStartedAtMs = Date.parse(String(statusResp?.started_at || '').trim()) || 0;
                        const localStartedAtMs = Number(job?.startedAt || 0) || 0;
                        const startedAtMs = backendStartedAtMs > 0 ? backendStartedAtMs : localStartedAtMs;
                        if (startedAtMs > 0 && (Date.now() - startedAtMs) > SUBJECT_IMAGE_JOB_MAX_RUNNING_MS) {
                            await forceClearSubjectImageJob(
                                entityId,
                                job,
                                `running longer than ${Math.round(SUBJECT_IMAGE_JOB_MAX_RUNNING_MS / 60000)} minutes`
                            );
                            continue;
                        }
                        statusUpdates[String(entityId)] = {
                            status,
                            statusFailureCount: 0,
                            lastStatusError: '',
                            lastPolledAt: Date.now(),
                            ...(localStartedAtMs <= 0 && backendStartedAtMs > 0 ? { startedAt: backendStartedAtMs } : {}),
                        };
                        continue;
                    }

                    if (status === 'succeeded' || status === 'completed') {
                        let recoveredUrl = '';
                        if (projectId) {
                            try {
                                recoveredUrl = await refreshPersistedSubjectEntityImage(entityId);
                            } catch (refreshErr) {
                                console.warn('Failed to refresh entity after succeeded image job without result URL', refreshErr);
                            }
                        }
                        if (recoveredUrl) {
                            if (getCurrentJobEntry(entityId, jobId)) {
                                clearLocalSubjectImageJobState(entityId);
                            }
                            if (isActivePoll() && shouldLogSubjectJobTerminal(jobId, 'success') && onLog) {
                                onLog(t(`主体生成完成：${job?.entityName || entityId}`, `Subject generation completed: ${job?.entityName || entityId}`), 'success');
                            }
                            refreshSubjectAssetsAfterImageCompletion(entityId);
                            notifyMainEnvironmentImage(entityId, recoveredUrl);
                            continue;
                        }

                        const now = Date.now();
                        const persistWaitStartedAt = Number(job?.persistWaitStartedAt || 0) || now;
                        const lastPersistWaitLogAt = Number(job?.lastPersistWaitLogAt || 0) || 0;
                        const persistWaitElapsed = now - persistWaitStartedAt;

                        if (persistWaitElapsed >= SUBJECT_IMAGE_JOB_PERSIST_WAIT_MS) {
                            if (getCurrentJobEntry(entityId, jobId)) {
                                clearLocalSubjectImageJobState(entityId);
                            }
                            if (isActivePoll() && shouldLogSubjectJobTerminal(jobId, 'persist_timeout') && onLog) {
                                onLog(
                                    t(
                                        `主体任务状态为完成，但等待稳定图片超时：${job?.entityName || entityId}`,
                                        `Subject job reported completed, but timed out waiting for a durable image URL: ${job?.entityName || entityId}`
                                    ),
                                    'warning'
                                );
                            }
                            continue;
                        }

                        if ((now - lastPersistWaitLogAt) >= SUBJECT_IMAGE_JOB_PERSIST_LOG_INTERVAL_MS && isActivePoll() && getCurrentJobEntry(entityId, jobId) && onLog) {
                            onLog(
                                t(
                                    `主体任务已完成，正在等待稳定图片入库：${job?.entityName || entityId}`,
                                    `Subject job completed and is waiting for durable image persistence: ${job?.entityName || entityId}`
                                ),
                                'process'
                            );
                        }

                        statusUpdates[String(entityId)] = {
                            status: 'persisting',
                            lastPolledAt: now,
                            statusFailureCount: 0,
                            lastStatusError: '',
                            persistWaitStartedAt,
                            lastPersistWaitLogAt: (now - lastPersistWaitLogAt) >= SUBJECT_IMAGE_JOB_PERSIST_LOG_INTERVAL_MS ? now : lastPersistWaitLogAt,
                        };
                        continue;
                    }

                    if (status === 'failed' || status === 'canceled' || status === 'cancelled' || status === 'error') {
                        const failureError = String(statusResp?.error || status || '').trim();
                        const failureErrorLower = failureError.toLowerCase();
                        const isFalseCallbackExhaust =
                            status === 'failed'
                            && (
                                failureErrorLower.includes('callback wait exhausted')
                                || failureErrorLower.includes('callback wait timed out')
                            );
                        if (isFalseCallbackExhaust) {
                            const now = Date.now();
                            const falseExhaustStartedAt = Number(job?.falseExhaustStartedAt || 0) || now;
                            const falseExhaustElapsed = now - falseExhaustStartedAt;
                            if (falseExhaustElapsed < SUBJECT_IMAGE_JOB_FALSE_EXHAUST_GRACE_MS) {
                                if (
                                    isActivePoll()
                                    && getCurrentJobEntry(entityId, jobId)
                                    && onLog
                                    && !job?.falseExhaustLogged
                                ) {
                                    onLog(
                                        t(
                                            `主体生成收到疑似误报失败，继续等待实际结果：${job?.entityName || entityId}`,
                                            `Subject generation got a likely false failure; still waiting for the real result: ${job?.entityName || entityId}`
                                        ),
                                        'warning'
                                    );
                                }
                                statusUpdates[String(entityId)] = {
                                    status: 'running',
                                    statusFailureCount: 0,
                                    lastStatusError: failureError,
                                    lastPolledAt: now,
                                    falseExhaustStartedAt,
                                    falseExhaustLogged: true,
                                };
                                continue;
                            }
                        }

                        if (getCurrentJobEntry(entityId, jobId)) {
                            clearLocalSubjectImageJobState(entityId);
                        }
                        if (isActivePoll() && shouldLogSubjectJobTerminal(jobId, 'failed') && onLog) {
                            onLog(t(`主体生成失败：${job?.entityName || entityId} - ${failureError || status}`, `Subject generation failed: ${job?.entityName || entityId} - ${failureError || status}`), 'error');
                        }
                        continue;
                    }
                }

                if (isActivePoll() && Object.keys(statusUpdates).length > 0) {
                    updateSubjectImageJobsAndStorage(prev => {
                        const base = { ...(prev || {}) };
                        let changed = false;
                        for (const [entityId, patch] of Object.entries(statusUpdates)) {
                            const existing = base[String(entityId)];
                            if (!existing) continue;
                            const nextEntry = {
                                ...existing,
                                ...patch,
                            };
                            const patchChanged = Object.keys(nextEntry).some((key) => nextEntry[key] !== existing[key]);
                            if (!patchChanged) continue;
                            base[String(entityId)] = {
                                ...nextEntry,
                            };
                            changed = true;
                        }
                        return changed ? base : prev;
                    });
                }

                if (isActivePoll() && completed.length > 0) {
                    updateSubjectImageJobsAndStorage(prev => {
                        const next = { ...(prev || {}) };
                        completed.forEach((entityId) => {
                            delete next[String(entityId)];
                        });
                        return next;
                    });
                }
            } finally {
                subjectImageJobPollingRef.current = false;
            }
        };

        void pollOnce();
        // Poll faster while waiting on OSS bind so durable URLs replace optimistic previews sooner.
        const hasPersistingJob = Object.values(subjectImageJobsRef.current || {}).some(
            (job) => String(job?.status || '').trim().toLowerCase() === 'persisting'
        );
        const timer = setInterval(() => {
            void pollOnce();
        }, hasPersistingJob ? 1200 : 2500);

        return () => {
            disposed = true;
            if (subjectImageJobPollTokenRef.current === pollToken) {
                subjectImageJobPollTokenRef.current += 1;
            }
            clearInterval(timer);
        };
        // Depend on job identity (entityId:jobId), not every status patch — otherwise each poll
        // tears down and recreates the interval and can skip ticks under the polling lock.
    }, [SUBJECT_IMAGE_JOB_FALSE_EXHAUST_GRACE_MS, SUBJECT_IMAGE_JOB_MAX_RUNNING_MS, SUBJECT_IMAGE_JOB_MAX_STATUS_FAILURES, SUBJECT_IMAGE_JOB_MAX_STATUS_FAILURES_PERSISTING, SUBJECT_IMAGE_JOB_PERSIST_LOG_INTERVAL_MS, SUBJECT_IMAGE_JOB_PERSIST_WAIT_MS, SUBJECT_IMAGE_JOB_STATUS_NOT_FOUND_GRACE_MS, applySubjectEntityImageLocally, clearLocalSubjectImageJobState, extractImageJobResultUrl, forceClearSubjectImageJob, isEphemeralProviderMediaUrl, onLog, projectId, refreshPersistedSubjectEntityImage, refreshSubjectAssetsAfterImageCompletion, shouldLogSubjectJobTerminal, subjectImageJobWatchKey, t]);

    const openMediaPicker = (callback, context = {}) => {
        setPickerConfig({ isOpen: true, callback, context });
    };

    useEffect(() => {
        allEntitiesRef.current = Array.isArray(allEntities) ? allEntities : [];
    }, [allEntities]);

    // Load entities - NOW FETCHES ALL and filters locally
    const loadEntities = useCallback(async () => {
        if (!projectId) return [];
        setEntityListLoading(true);
        try {
            const data = await fetchEntities(projectId, {
                include_project_null_episode: true,
            });
            const processedData = Array.isArray(data) ? data.map(item => {
                const stableEntityId = String(item?.id || '').trim();
                const recentImage = recentlyCompletedSubjectImageUrlsRef.current?.[stableEntityId] || null;
                const recentImageUrl = String(recentImage?.imageUrl || '').trim();
                const recentUpdatedAt = Number(recentImage?.updatedAt || 0) || 0;
                const backendImageUrl = String(item?.image_url || '').trim();
                const recentStillValid = Boolean(
                    stableEntityId
                    && recentImageUrl
                    && recentUpdatedAt > 0
                    && (Date.now() - recentUpdatedAt) < RECENT_SUBJECT_IMAGE_URL_TTL_MS
                );
                const backendIsDurable = Boolean(
                    backendImageUrl
                    && !entityImageNeedsOssPersist({ ...item, image_url: backendImageUrl })
                );

                if (backendImageUrl && recentImageUrl && backendImageUrl === recentImageUrl) {
                    delete recentlyCompletedSubjectImageUrlsRef.current[stableEntityId];
                } else if (backendIsDurable && recentStillValid) {
                    // Prefer durable backend over optimistic temp preview; keep retry window.
                    recentlyCompletedSubjectImageUrlsRef.current[stableEntityId] = {
                        imageUrl: backendImageUrl,
                        updatedAt: Date.now(),
                    };
                }

                const keepRecentImage = Boolean(
                    recentStillValid
                    && !backendIsDurable
                    && (
                        !backendImageUrl
                        || backendImageUrl !== recentImageUrl
                    )
                );
                const prevLocalImageUrl = String(
                    (allEntitiesRef.current || []).find((entry) => String(entry?.id || '') === stableEntityId)?.image_url || ''
                ).trim();
                const keepPrevLocalImage = Boolean(
                    recentStillValid
                    && !backendIsDurable
                    && !backendImageUrl
                    && prevLocalImageUrl
                    && prevLocalImageUrl === recentImageUrl
                );
                let resolvedImageUrl = keepRecentImage
                    ? recentImageUrl
                    : (keepPrevLocalImage ? prevLocalImageUrl : backendImageUrl);
                const localEntity = (allEntitiesRef.current || []).find((entry) => String(entry?.id || '') === stableEntityId);
                const sheetDisplay = mainEnvironmentDisplayImageUrl(item, resolvedImageUrl, localEntity);
                if (sheetDisplay && sheetDisplay !== resolvedImageUrl) {
                    resolvedImageUrl = sheetDisplay;
                    recentlyCompletedSubjectImageUrlsRef.current = {
                        ...(recentlyCompletedSubjectImageUrlsRef.current || {}),
                        [stableEntityId]: {
                            imageUrl: sheetDisplay,
                            updatedAt: Date.now(),
                        },
                    };
                    const repairKey = `${stableEntityId}::${backendImageUrl}`;
                    if (backendImageUrl && !quadSheetRepairRef.current.has(repairKey)) {
                        quadSheetRepairRef.current.add(repairKey);
                        void updateEntity(stableEntityId, { image_url: sheetDisplay }).catch(() => {
                            quadSheetRepairRef.current.delete(repairKey);
                        });
                    }
                }
                const nextItem = resolvedImageUrl && resolvedImageUrl !== backendImageUrl
                    ? { ...item, image_url: resolvedImageUrl }
                    : item;
                if (nextItem.type === 'environment' && (nextItem.name === '封面海报' || nextItem.name_en === 'Cover Poster')) {
                    return { ...nextItem, type: 'poster' };
                }
                return withFreshLayoutPictures(nextItem, freshLayoutRef.current);
            }) : [];
            setAllEntities(processedData);
            return processedData;
        } catch (e) {
            console.error(e);
            return [];
        } finally {
            setEntityListLoading(false);
        }
    }, [projectId]);

    useEffect(() => {
        loadEntitiesRef.current = loadEntities;
    }, [loadEntities]);

    const mediaReloadTick = useMediaReloadTick();

    useTabMediaRefreshEffect({
        tabMediaRefreshSignal,
        isTabActive,
        onRefresh: loadEntities,
    });

    const awaitShotGenerationEntities = useCallback(async () => {
        if (!projectId) return Array.isArray(entities) ? entities : [];
        if (Array.isArray(entities) && entities.length > 0 && !entityListLoading) {
            return entities;
        }
        const loaded = await loadEntities();
        if (Array.isArray(loaded) && loaded.length > 0) {
            return loaded;
        }
        return Array.isArray(entities) ? entities : [];
    }, [entities, entityListLoading, loadEntities, projectId]);

    useEffect(() => {
        if (!projectId) return;

        let cancelled = false;
        const scheduleLoad = () => {
            if (cancelled) return;
            void loadEntities();
        };

        if (typeof window !== 'undefined' && typeof window.requestIdleCallback === 'function') {
            const idleId = window.requestIdleCallback(scheduleLoad, { timeout: 1500 });
            return () => {
                cancelled = true;
                window.cancelIdleCallback(idleId);
            };
        }

        const timerId = window.setTimeout(scheduleLoad, 0);
        return () => {
            cancelled = true;
            window.clearTimeout(timerId);
        };
    }, [loadEntities, projectId]);

    useEffect(() => {
        setEntityEpisodeScope(currentEpisode?.id ? 'current' : 'all');
    }, [currentEpisode?.id]);

    const scopedEntities = useMemo(() => {
        const baseEntities = (allEntities || []);
        if (entityEpisodeScope !== 'current') {
            return baseEntities;
        }
        const currentEpisodeId = String(currentEpisode?.id || '').trim();
        if (!currentEpisodeId) {
            return baseEntities;
        }
        return baseEntities.filter((entity) => String(entity?.episode_id || '').trim() === currentEpisodeId);
    }, [allEntities, currentEpisode?.id, entityEpisodeScope]);

    // Local Filtering based on subTab + episode scope
    useEffect(() => {
        setEntities((prevEntities) => {
            const prevById = new Map(
                (Array.isArray(prevEntities) ? prevEntities : []).map((entry) => [String(entry?.id || ''), entry])
            );
            return scopedEntities
                .filter((entry) => entry.type === subTab)
                .map((entry) => {
                    const stableEntityId = String(entry?.id || '').trim();
                    if (String(entry?.image_url || '').trim()) {
                        return withFreshLayoutPictures(entry, freshLayoutRef.current);
                    }
                    const recentImage = recentlyCompletedSubjectImageUrlsRef.current?.[stableEntityId] || null;
                    const recentImageUrl = String(recentImage?.imageUrl || '').trim();
                    const recentUpdatedAt = Number(recentImage?.updatedAt || 0) || 0;
                    const recentStillValid = Boolean(
                        stableEntityId
                        && recentImageUrl
                        && recentUpdatedAt > 0
                        && (Date.now() - recentUpdatedAt) < RECENT_SUBJECT_IMAGE_URL_TTL_MS
                    );
                    if (recentStillValid) {
                        return withFreshLayoutPictures({ ...entry, image_url: recentImageUrl }, freshLayoutRef.current);
                    }
                    const prevImageUrl = String(prevById.get(stableEntityId)?.image_url || '').trim();
                    if (prevImageUrl) {
                        return withFreshLayoutPictures({ ...entry, image_url: prevImageUrl }, freshLayoutRef.current);
                    }
                    return withFreshLayoutPictures(entry, freshLayoutRef.current);
                });
        });
    }, [scopedEntities, subTab]);

    const subjectCategoryStats = useMemo(() => {
        return scopedEntities.reduce((stats, entity) => {
            const entityType = String(entity?.type || '').toLowerCase();
            if (Object.prototype.hasOwnProperty.call(stats, entityType)) {
                stats[entityType].total += 1;
                if (entity.image_url) {
                    stats[entityType].generated += 1;
                }
            }
            return stats;
        }, { 
            character: { total: 0, generated: 0 }, 
            environment: { total: 0, generated: 0 }, 
            prop: { total: 0, generated: 0 }, 
            poster: { total: 0, generated: 0 } 
        });
    }, [scopedEntities]);

    const pendingBatchGenerateCounts = useMemo(() => {
        const pending = (scopedEntities || []).filter((entity) => !String(entity?.image_url || '').trim());
        const typeOf = (entity) => String(entity?.type || entity?.entity_type || entity?.subject_type || '').trim().toLowerCase();
        return {
            all: pending.length,
            character: pending.filter((entity) => typeOf(entity) === 'character').length,
            environment: pending.filter((entity) => typeOf(entity) === 'environment').length,
            environment_main: pending.filter((entity) => isReusableMainEnvironmentAsset(entity)).length,
            prop: pending.filter((entity) => typeOf(entity) === 'prop').length,
            poster: pending.filter((entity) => {
                const entityType = typeOf(entity);
                return entityType === 'poster' || entityType === 'cover_poster';
            }).length,
        };
    }, [scopedEntities]);

    // Create Entity
    const [isAnalyzingEntity, setIsAnalyzingEntity] = useState(false);

    const handleAnalyzeEntity = async (entity) => {
        if (!entity || !entity.id || !entity.image_url) {
            alert("No entity or image selected.");
            return;
        }

        const formatEntityAnalysisError = (error) => {
            const detail = error?.response?.data?.detail;
            if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
                const parts = [
                    detail.message,
                    detail.code,
                    detail.stage,
                    (detail.provider || detail.model)
                        ? `provider=${detail.provider || 'unknown'} model=${detail.model || 'unknown'}`
                        : '',
                ].filter(Boolean);
                if (parts.length > 0) return parts.join(' | ');
                try {
                    return JSON.stringify(detail);
                } catch {
                    return error?.message || 'Unknown analysis error';
                }
            }
            return detail || error?.message || 'Unknown analysis error';
        };
        
        setIsAnalyzingEntity(true);
        if (onLog) onLog(`Analyzing image for subject ${entity.name} in background...`, "process");
        
        try {
            persistAnalyzingEntities({ ...analyzingEntities, [String(entity.id)]: { startedAt: Date.now(), initialAnalysisTime: getEntityAnalysisTime(entity) } });
            const updated = await analyzeEntityImage(entity.id, 'script_analysis', null, { background: true });
            if (updated) {
                persistAnalyzingEntities(prev => ({ ...prev, [String(entity.id)]: { startedAt: Date.now(), initialAnalysisTime: getEntityAnalysisTime(updated) } }));
            }
            setSelectedEntity(prev => (prev?.id === updated.id ? updated : prev));
            setViewingEntity(prev => (prev?.id === updated.id ? updated : prev));
            setEntities(prev => prev.map(e => String(e.id) === String(updated.id) ? updated : e));
            setAllEntities(prev => prev.map(e => String(e.id) === String(updated.id) ? updated : e));
            if (onLog) onLog("Subject analysis started in background.", "success");
            return updated;
        } catch (e) {
            console.error(e);
            alert("Analysis failed: " + formatEntityAnalysisError(e));
            if (onLog) onLog("Analysis failed.", "error");
            return null;
        } finally {
            setIsAnalyzingEntity(false);
        }
    };

    const collectAssetUrlTokens = useCallback((rawUrl) => {
        const tokens = new Set();
        const stableRaw = String(rawUrl || '').trim();
        if (!stableRaw) return tokens;

        const pushToken = (value) => {
            const stable = String(value || '').trim().toLowerCase();
            if (!stable) return;
            tokens.add(stable);
        };

        pushToken(stableRaw);

        let parsedPath = '';
        try {
            const parsed = new URL(stableRaw, window.location.origin);
            parsedPath = decodeURIComponent(String(parsed.pathname || '')).trim();
        } catch {
            try {
                parsedPath = decodeURIComponent(stableRaw).trim();
            } catch {
                parsedPath = stableRaw;
            }
        }

        if (!parsedPath) return tokens;

        pushToken(parsedPath);
        const stripped = parsedPath.replace(/^\/+/, '');
        pushToken(stripped);

        if (parsedPath.includes('/uploads/')) {
            const idx = parsedPath.indexOf('/uploads/');
            const tail = parsedPath.slice(idx + '/uploads/'.length);
            pushToken(tail);
            pushToken(`uploads/${tail}`);
        }

        if (stripped.startsWith('uploads/')) {
            pushToken(stripped.slice('uploads/'.length));
        }

        const segments = parsedPath.split('/').filter(Boolean);
        if (segments.length > 0) {
            pushToken(segments[segments.length - 1]);
        }

        return tokens;
    }, []);

    const buildUploadedImageTokenSet = useCallback(async () => {
        const tokenSet = new Set();
        const assetRows = await fetchAssets();
        const imageAssets = Array.isArray(assetRows) ? assetRows.filter((item) => String(item?.type || '').toLowerCase() === 'image') : [];
        imageAssets.forEach((asset) => {
            const meta = asset?.meta_info && typeof asset.meta_info === 'object' ? asset.meta_info : {};
            const source = String(meta?.source || '').trim().toLowerCase();
            if (source !== 'file_upload') return;
            const tokens = collectAssetUrlTokens(asset?.url);
            tokens.forEach((token) => tokenSet.add(token));
        });
        return tokenSet;
    }, [collectAssetUrlTokens]);

    const isUserUploadedEntityImage = useCallback((entity, uploadedTokenSet) => {
        if (!entity || !entity.id) return false;
        const imageUrl = String(entity?.image_url || '').trim();
        if (!imageUrl) return false;
        const tokenSet = uploadedTokenSet instanceof Set ? uploadedTokenSet : new Set();
        if (tokenSet.size === 0) return false;
        const tokens = collectAssetUrlTokens(imageUrl);
        for (const token of tokens) {
            if (tokenSet.has(token)) return true;
        }
        return false;
    }, [collectAssetUrlTokens]);

    const getEntityCustomAttributes = useCallback((entity) => {
        const raw = entity?.custom_attributes;
        if (!raw) return {};
        if (typeof raw === 'string') {
            try {
                const parsed = JSON.parse(raw);
                return parsed && typeof parsed === 'object' ? parsed : {};
            } catch {
                return {};
            }
        }
        return typeof raw === 'object' ? raw : {};
    }, []);

    const isEntityAnalyzed = useCallback((entity) => {
        const attrs = getEntityCustomAttributes(entity);
        const analysisResult = attrs?.analysis_result;
        if (!analysisResult) return false;

        if (typeof analysisResult === 'string') {
            return analysisResult.trim().length > 0;
        }

        if (typeof analysisResult !== 'object') {
            return false;
        }

        // As long as analysis_result is an object with keys (e.g. timestamp, content), it is considered analyzed.
        return Object.keys(analysisResult).length > 0;
    }, [getEntityCustomAttributes]);

    const handleBatchAnalyzeExistingSubjects = async () => {
        const runtimeSnapshot = getSubjectBatchSnapshot();
        if (runtimeSnapshot?.analyze?.running && runtimeSnapshot?.analyze?.scopeKey === subjectBatchScopeKey) {
            alert(t('批量提示词反推任务正在运行中，请稍候。', 'Batch prompt reverse task is already running.'));
            return;
        }

        if (runtimeSnapshot?.reconstruct?.running && runtimeSnapshot?.reconstruct?.scopeKey === subjectBatchScopeKey) {
            alert(t('批量参考生图任务正在运行中，请稍候。', 'Batch reference image generation task is already running.'));
            return;
        }

        if (isBatchReconstructingEntities) {
            alert(t('批量参考生图任务正在运行中，请稍候。', 'Batch reference image generation task is already running.'));
            return;
        }

        let uploadedImageTokens = new Set();
        try {
            uploadedImageTokens = await buildUploadedImageTokenSet();
        } catch (e) {
            const detail = e?.response?.data?.detail || e?.message || 'Unknown error';
            alert(t(`读取上传资产失败：${detail}`, `Failed to load uploaded assets: ${detail}`));
            return;
        }

        const hasImageEntities = allEntities.filter(item => item?.id && String(item?.image_url || '').trim());
        const targets = hasImageEntities.filter((item) => isUserUploadedEntityImage(item, uploadedImageTokens));
        const skippedSystemCount = Math.max(0, hasImageEntities.length - targets.length);
        if (targets.length === 0) {
            alert(t('当前没有可分析的“用户上传图片”主体。系统生成图片将被自动跳过。', 'No user-uploaded subject images available for analysis. System-generated images are skipped.'));
            return;
        }

        const confirmed = await confirmUiMessage(t(
            `将批量提示词反推并反写 ${targets.length} 个“用户上传图片”主体信息 ${skippedSystemCount > 0 ? `（自动跳过系统生图 ${skippedSystemCount} 个）` : ''}，是否继续？`,
            `Run batch prompt reverse and write back metadata for ${targets.length} user-uploaded subject images${skippedSystemCount > 0 ? ` (skip ${skippedSystemCount} system-generated)` : ''}?`
        ));
        if (!confirmed) return;

        subjectBatchAnalyzeStopRequestedRef.current = false;
        const batchSessionId = `subject-analyze-batch-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
        subjectBatchAnalyzeSessionRef.current = batchSessionId;

        updateAnalyzeBatchRuntimeState(true, { current: 0, total: targets.length, status: t('准备开始...', 'Preparing...') });

        let successCount = 0;
        let failedCount = 0;
        let processedCount = 0;

        try {
            const shouldStopBatchAnalyze = () => (
                subjectBatchAnalyzeSessionRef.current !== batchSessionId
                || subjectBatchAnalyzeStopRequestedRef.current
            );
            let nextTargetIndex = 0;
            const workerCount = Math.max(1, Math.min(SUBJECT_BATCH_PARALLEL_LIMIT, targets.length));

            const runAnalyzeWorker = async () => {
                while (!shouldStopBatchAnalyze()) {
                    const targetIndex = nextTargetIndex;
                    nextTargetIndex += 1;
                    const entity = targets[targetIndex];
                    if (!entity) return;

                    const entityLabel = entity?.name || entity?.name_en || entity?.id;
                    updateAnalyzeBatchRuntimeState(true, {
                        current: Math.min(processedCount + 1, targets.length),
                        total: targets.length,
                        status: t(`AI品控查阅中：`, `Analyzing: ${entityLabel}`),
                    });

                    try {
                        const updated = await analyzeEntityImage(entity.id, 'script_analysis');
                        if (shouldStopBatchAnalyze()) {
                            continue;
                        }
                        setAllEntities(prev => prev.map(e => String(e.id) === String(updated.id) ? updated : e));
                        setEntities(prev => prev.map(e => String(e.id) === String(updated.id) ? updated : e));
                        setViewingEntity(prev => (prev?.id === updated.id ? updated : prev));
                        successCount += 1;
                    } catch (error) {
                        if (shouldStopBatchAnalyze()) {
                            continue;
                        }
                        failedCount += 1;
                        if (onLog) {
                            onLog(
                                t(
                                    `批量提示词反推失败：${entityLabel} - ${error?.response?.data?.detail || error?.message || 'Unknown error'}`,
                                    `Batch prompt reverse failed: ${entityLabel} - ${error?.response?.data?.detail || error?.message || 'Unknown error'}`
                                ),
                                'error'
                            );
                        }
                    } finally {
                        processedCount += 1;
                        updateAnalyzeBatchRuntimeState(true, {
                            current: processedCount,
                            total: targets.length,
                            status: t(`已处理 ${processedCount}/${targets.length}`, `Processed ${processedCount}/${targets.length}`),
                        });
                    }
                }
            };

            await Promise.allSettled(Array.from({ length: workerCount }, () => runAnalyzeWorker()));

            if (subjectBatchAnalyzeSessionRef.current !== batchSessionId || subjectBatchAnalyzeStopRequestedRef.current) {
                const stoppedSummary = t(
                    `批量提示词反推已停止：成功 ${successCount}，失败 ${failedCount}`,
                    `Batch prompt reverse stopped: ${successCount} succeeded, ${failedCount} failed`
                );
                if (onLog) onLog(stoppedSummary, 'warning');
                alert(stoppedSummary);
                return;
            }

            const summary = t(
                `批量提示词反推完成（仅用户上传图片）：成功 ${successCount}，失败 ${failedCount}${skippedSystemCount > 0 ? `，跳过系统生成 ${skippedSystemCount}` : ''}`,
                `Batch prompt reverse complete (uploaded images only): ${successCount} succeeded, ${failedCount} failed${skippedSystemCount > 0 ? `, skipped ${skippedSystemCount} system-generated` : ''}`
            );
            if (onLog) onLog(summary, failedCount > 0 ? 'warning' : 'success');
            alert(summary);
        } finally {
            if (subjectBatchAnalyzeSessionRef.current === batchSessionId) {
                subjectBatchAnalyzeSessionRef.current = '';
            }
            subjectBatchAnalyzeStopRequestedRef.current = false;
            updateAnalyzeBatchRuntimeState(false, null);
        }
    };

    const reconstructEntityAssetCore = useCallback(async (entity, onProgress, runtimeOptions = null) => {
        const progress = typeof onProgress === 'function' ? onProgress : () => {};
        const shouldStop = typeof runtimeOptions?.shouldStop === 'function' ? runtimeOptions.shouldStop : () => false;
        const onJobCreated = typeof runtimeOptions?.onJobCreated === 'function' ? runtimeOptions.onJobCreated : null;

        if (shouldStop()) {
            throw new Error('__subject_batch_stop__');
        }

        const setStep = (step, zh, en, percent) => {
            progress({ step, label: t(zh, en), percent: Number(percent || 0) });
        };

        setStep('analyzing', '正在分析当前图片...', 'Analyzing current image...', 20);
        const analyzed = await analyzeEntityImage(entity.id, 'script_analysis');
        if (shouldStop()) {
            throw new Error('__subject_batch_stop__');
        }
        setViewingEntity(prev => (prev?.id === analyzed.id ? analyzed : prev));
        setEntities(prev => prev.map(e => String(e.id) === String(analyzed.id) ? analyzed : e));
        setAllEntities(prev => prev.map(e => String(e.id) === String(analyzed.id) ? analyzed : e));

        setStep('prompt', '正在整理新的提示词...', 'Refining prompt...', 55);

        const epInfo = currentEpisode?.episode_info || {};
        const preferredImageSize = getEpisodePreferredImageSize(epInfo);
        let rawPrompt = getEntityPromptByLang(analyzed, resolvedPromptSubmitLang);
        if (!rawPrompt && analyzed.description) {
            const match = analyzed.description.match(/Prompt:\s*(.*)/);
            if (match && match[1]) {
                rawPrompt = match[1].trim();
            }
        }

        const derivedEnvironment = omitsProjectStyleInjection(analyzed || entity);
        let finalPrompt = processPrompt(
            rawPrompt,
            derivedEnvironment ? episodeInfoWithoutProjectStyle(epInfo) : epInfo,
            allEntities
        ) || rawPrompt || '';
        if (derivedEnvironment) {
            finalPrompt = stripProjectStyleInjection(finalPrompt);
        } else {
            const infoSource = epInfo.e_global_info || epInfo;
            const suffixes = [
                infoSource?.type,
                infoSource?.lighting,
                infoSource?.tech_params?.visual_standard?.quality,
            ].filter(Boolean);
            if (suffixes.length > 0) {
                finalPrompt = `${finalPrompt}${finalPrompt ? ', ' : ''}${suffixes.join(', ')}`;
            }
            finalPrompt = prependEntityGlobalStyleToPromptHead(finalPrompt, { injectIfMissing: true });
        }

        const primaryRefUrl = String(analyzed?.image_url || entity?.image_url || '').trim();
        const depUrls = [];
        const deps = parseVisualDependencies(analyzed.visual_dependencies);
        deps.forEach(dep => {
            const target = resolveDependencyEntity(
                dep,
                allEntities,
                analyzed?.episode_id || entity?.episode_id || currentEpisode?.id,
                dependencyEpisodeNumberOf(episodes)
            );
            if (target?.image_url) depUrls.push(target.image_url);
        });
        const combinedRefs = [primaryRefUrl, ...depUrls]
            .map(url => String(url || '').trim())
            .filter(Boolean);
        const uniqueRefs = [...new Set(combinedRefs)];

        if (shouldStop()) {
            throw new Error('__subject_batch_stop__');
        }

        setStep('generating', '正在根据新提示词生成图片...', 'Generating image with new prompt...', 80);
        const imagePrompt = isMainEnvironmentEntity(analyzed || entity)
            ? applyQuadProportionLocks(quadImagePrompt(finalPrompt), analyzed || entity)
            : finalPrompt;
        const { prompt: submissionPrompt, negative_prompt: entityNegativePrompt } = buildEntityImageGenerationPrompts(
            imagePrompt,
            rawPrompt,
            analyzed || entity,
            allEntities
        );
        const asset = await generateImage(submissionPrompt, null, uniqueRefs.length > 0 ? uniqueRefs : null, {
            function_name: (deps && deps.length > 0) ? 'generate_subjects_i2i' : 'generate_subjects_t2i',
            project_id: projectId,
            episode_id: currentEpisode?.id,
            entity_id: analyzed?.id,
            entity_name: analyzed?.name || analyzed?.name_en,
            subject_name: analyzed?.name || analyzed?.name_en,
            subject_type: analyzed?.type,
            entity_type: analyzed?.type,
            prompt_language: resolvedPromptSubmitLang,
            asset_type: 'subject',
            ...(preferredImageSize ? { image_size: preferredImageSize } : {}),
            negative_prompt: entityNegativePrompt,
            ...(onJobCreated ? { on_job_created: onJobCreated } : {})
        });

        if (shouldStop()) {
            throw new Error('__subject_batch_stop__');
        }

        const generatedAssetUrl = extractImageJobResultUrl(asset);
        if (!generatedAssetUrl) {
            throw new Error(t('生成结果缺少图片地址', 'Generated result missing image URL'));
        }

        let resolvedAssetUrl = String(generatedAssetUrl || '').trim();
        if (isEphemeralProviderMediaUrl(resolvedAssetUrl)) {
            if (onLog) {
                onLog(
                    t(
                        `主体重构返回了临时图片地址，正在等待稳定图片入库：${analyzed?.name || analyzed?.name_en || analyzed?.id}`,
                        `Subject reconstruction returned a temporary image URL; waiting for durable image persistence: ${analyzed?.name || analyzed?.name_en || analyzed?.id}`
                    ),
                    'process'
                );
            }
            resolvedAssetUrl = await awaitPersistedSubjectEntityImage(analyzed.id, {
                initialUrl: resolvedAssetUrl,
                entityName: analyzed?.name || analyzed?.name_en || analyzed?.id,
            });
            if (!resolvedAssetUrl) {
                throw new Error(t('等待主体稳定图片地址超时', 'Timed out waiting for durable subject image URL'));
            }
        }

        await updateEntity(analyzed.id, { image_url: resolvedAssetUrl });
        const updatedEntity = { ...analyzed, image_url: resolvedAssetUrl };
        applySubjectEntityImageLocally(analyzed.id, resolvedAssetUrl);

        setStep('done', '重构完成', 'Refactor completed', 100);
        return updatedEntity;
    }, [allEntities, awaitPersistedSubjectEntityImage, currentEpisode?.episode_info, currentEpisode?.id, episodes, getEntityPromptByLang, isEphemeralProviderMediaUrl, onLog, prependEntityGlobalStyleToPromptHead, projectId, resolvedPromptSubmitLang, t]);

    const handleBatchAnalyzeAndReconstructSubjects = async () => {
        const runtimeSnapshot = getSubjectBatchSnapshot();
        if (
            (runtimeSnapshot?.generate?.running && runtimeSnapshot?.generate?.scopeKey === subjectBatchScopeKey) ||
            (runtimeSnapshot?.analyze?.running && runtimeSnapshot?.analyze?.scopeKey === subjectBatchScopeKey) ||
            (runtimeSnapshot?.reconstruct?.running && runtimeSnapshot?.reconstruct?.scopeKey === subjectBatchScopeKey) ||
            isBatchGeneratingEntities ||
            isBatchAnalyzingEntities ||
            isReconstructingEntity
        ) {
            alert(t('有其他批量任务正在运行，请稍后。', 'Another batch task is running. Please wait.'));
            return;
        }

        let uploadedImageTokens = new Set();
        try {
            uploadedImageTokens = await buildUploadedImageTokenSet();
        } catch (e) {
            const detail = e?.response?.data?.detail || e?.message || 'Unknown error';
            alert(t(`读取上传资产失败：${detail}`, `Failed to load uploaded assets: ${detail}`));
            return;
        }

        const hasImageEntities = allEntities.filter(item => item?.id && String(item?.image_url || '').trim());
        const targets = hasImageEntities.filter((item) => isUserUploadedEntityImage(item, uploadedImageTokens));
        const skippedSystemCount = Math.max(0, hasImageEntities.length - targets.length);
        if (targets.length === 0) {
            alert(t('当前没有可执行“批量参考生图”的用户上传图片主体。', 'No user-uploaded subject images available for batch reference image generation.'));
            return;
        }

        const confirmMessageZh = skippedSystemCount > 0
            ? `将对 ${targets.length} 个“用户上传图片”主体执行“批量参考生图”（自动跳过系统生成 ${skippedSystemCount} 个），是否继续？`
            : `将对 ${targets.length} 个“用户上传图片”主体执行“批量参考生图”，是否继续？`;
        const confirmMessageEn = skippedSystemCount > 0
            ? `Run batch reference image generation for ${targets.length} user-uploaded subject images (skip ${skippedSystemCount} system-generated)?`
            : `Run batch reference image generation for ${targets.length} user-uploaded subject images?`;
        const confirmed = await confirmUiMessage(t(confirmMessageZh, confirmMessageEn));
        if (!confirmed) return;

        subjectBatchReconstructStopRequestedRef.current = false;
        const batchSessionId = `subject-reference-batch-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
        subjectBatchReconstructSessionRef.current = batchSessionId;

        updateReconstructBatchRuntimeState(true, { current: 0, total: targets.length, status: t('准备开始...', 'Preparing...') });

        let successCount = 0;
        let failedCount = 0;
        let processedCount = 0;

        try {
            const shouldStopBatchReconstruct = () => (
                subjectBatchReconstructSessionRef.current !== batchSessionId
                || subjectBatchReconstructStopRequestedRef.current
            );
            let nextTargetIndex = 0;
            const workerCount = Math.max(1, Math.min(SUBJECT_BATCH_PARALLEL_LIMIT, targets.length));

            const runReconstructWorker = async () => {
                while (!shouldStopBatchReconstruct()) {
                    const targetIndex = nextTargetIndex;
                    nextTargetIndex += 1;
                    const entity = targets[targetIndex];
                    if (!entity) return;

                    const entityLabel = entity?.name || entity?.name_en || entity?.id;
                    updateReconstructBatchRuntimeState(true, {
                        current: Math.min(processedCount + 1, targets.length),
                        total: targets.length,
                        status: t(
                            `处理中：${entityLabel}`,
                            `Processing: ${entityLabel}`
                        ),
                    });

                    let createdJobId = '';
                    try {
                        const updated = await reconstructEntityAssetCore(entity, null, {
                            shouldStop: shouldStopBatchReconstruct,
                            onJobCreated: (jobId) => {
                                const stableJobId = String(jobId || '').trim();
                                if (!stableJobId) return;
                                createdJobId = stableJobId;
                                if (shouldStopBatchReconstruct()) {
                                    void stopGenerationJob('image', stableJobId, { force: true });
                                    return;
                                }
                                trackSubjectBatchImageJob('reconstruct', entity, stableJobId);
                            },
                        });

                        if (shouldStopBatchReconstruct()) {
                            continue;
                        }

                        if (!updated?.id) {
                            throw new Error('Reconstructed subject result missing entity payload');
                        }
                        successCount += 1;
                    } catch (error) {
                        if (shouldStopBatchReconstruct() || isSubjectBatchStopSignal(error)) {
                            continue;
                        }
                        failedCount += 1;
                        if (onLog) {
                            onLog(
                                t(
                                    `批量参考生图失败：${entityLabel} - ${error?.response?.data?.detail || error?.message || 'Unknown error'}`,
                                    `Batch reference image generation failed: ${entityLabel} - ${error?.response?.data?.detail || error?.message || 'Unknown error'}`
                                ),
                                'error'
                            );
                        }
                    } finally {
                        if (createdJobId) {
                            untrackSubjectBatchImageJob('reconstruct', entity?.id);
                        }
                        processedCount += 1;
                        updateReconstructBatchRuntimeState(true, {
                            current: processedCount,
                            total: targets.length,
                            status: t(`已处理 ${processedCount}/${targets.length}`, `Processed ${processedCount}/${targets.length}`),
                        });
                    }
                }
            };

            await Promise.allSettled(Array.from({ length: workerCount }, () => runReconstructWorker()));

            if (subjectBatchReconstructSessionRef.current !== batchSessionId || subjectBatchReconstructStopRequestedRef.current) {
                const stoppedSummary = t(
                    `批量参考生图已停止：成功 ${successCount}，失败 ${failedCount}`,
                    `Batch reference image generation stopped: ${successCount} succeeded, ${failedCount} failed`
                );
                if (onLog) onLog(stoppedSummary, 'warning');
                alert(stoppedSummary);
                return;
            }

            const summary = t(
                `批量参考生图完成（仅用户上传图片）：成功 ${successCount}，失败 ${failedCount}${skippedSystemCount > 0 ? `，跳过系统生成 ${skippedSystemCount}` : ''}`,
                `Batch reference image generation complete (uploaded images only): ${successCount} succeeded, ${failedCount} failed${skippedSystemCount > 0 ? `, skipped ${skippedSystemCount} system-generated` : ''}`
            );
            if (onLog) onLog(summary, failedCount > 0 ? 'warning' : 'success');
            alert(summary);
        } finally {
            if (subjectBatchReconstructSessionRef.current === batchSessionId) {
                subjectBatchReconstructSessionRef.current = '';
            }
            subjectBatchReconstructActiveJobsRef.current.clear();
            updateSubjectImageJobsAndStorage(prev => {
                const next = { ...(prev || {}) };
                targets.forEach((entity) => {
                    const stableEntityId = String(entity?.id || '').trim();
                    if (!stableEntityId) return;
                    const existing = next[stableEntityId];
                    if (!existing) return;
                    if (String(existing?.jobKind || 'reconstruct').trim() !== 'reconstruct') return;
                    delete next[stableEntityId];
                });
                return next;
            });
            setStoppingSubjectImageJobs(prev => {
                const next = { ...(prev || {}) };
                targets.forEach((entity) => {
                    const stableEntityId = String(entity?.id || '').trim();
                    if (!stableEntityId) return;
                    delete next[stableEntityId];
                });
                return next;
            });
            clearPendingSubjectBatchImagePlaceholders();
            subjectBatchReconstructStopRequestedRef.current = false;
            updateReconstructBatchRuntimeState(false, null);
        }
    };

    const handleReconstructEntityAsset = async (entity) => {
        if (!entity || !entity.id || !entity.image_url) {
            alert(t('请先为主体选择一张现有图片再重构。', 'Please select an existing subject image before refactoring.'));
            return;
        }

        if (!await confirmUiMessage(t(
            `将基于当前图片分析并重写提示词，然后重新生成 ${entity.name || '该主体'} 的图片。是否继续？`,
            `This will analyze the current image, rewrite prompt, and regenerate image for ${entity.name || 'this subject'}. Continue?`
        ))) return;

        setIsReconstructingEntity(true);
        setReconstructProgress({ step: 'analyzing', label: t('正在分析当前图片...', 'Analyzing current image...'), percent: 20 });
        if (onLog) onLog(`Refactoring subject asset: ${entity.name || entity.name_en || entity.id}`, 'process');

        try {
            await reconstructEntityAssetCore(entity, (progress) => {
                setReconstructProgress(progress);
            });
            if (onLog) onLog(`Subject asset refactor completed: ${entity.name || entity.name_en || entity.id}`, 'success');
        } catch (e) {
            console.error(e);
            alert(t('资产重构失败：', 'Asset refactor failed: ') + (e.response?.data?.detail || e.message));
            if (onLog) onLog(`Subject asset refactor failed: ${entity.name || entity.name_en || entity.id}`, 'error');
        } finally {
            setIsReconstructingEntity(false);
            setTimeout(() => setReconstructProgress(null), 1200);
        }
    };

    const handleCreate = async () => {
        setCreateMode('manual');
        setCreateMode('manual');
        // Create a temporary "New Entity" state to open the modal in "Create Mode"
        // We use a special ID 'new' to signal that this is not yet in DB
        setRefImage(null);
        setViewingEntity({
            id: 'new',
            name: '',
            type: subTab,
            description: '',
            anchor_description: '',
            generation_prompt_en: '',
            generation_prompt_cn: '',
            appearance_cn: '',
            clothing: '',
            visual_params: '',
            atmosphere: '',
            narrative_description: '',
            name_en: '',
            role: '',
            archetype: '',
            gender: '',
            video_url: '',
            audio_url: '',
        });
    };

    // Helper: Update Field (Sync to DB if not new)
    const handleFieldUpdate = (field, value) => {
        if (!viewingEntity) return;
        
        // Always update local viewing state
        setViewingEntity(prev => ({ ...prev, [field]: value }));

        // Only sync to server if it's an existing entity
        if (viewingEntity.id !== 'new') {
            const updated = { ...viewingEntity, [field]: value };
            
            // Optimistic Update
            setEntities(prev => prev.map(ent => String(ent.id) === String(updated.id) ? updated : ent));
            setAllEntities(prev => prev.map(ent => String(ent.id) === String(updated.id) ? updated : ent));
            
            updateEntity(updated.id, { [field]: value }).catch(console.error);
        }
    };

    const copyEntityDetailUrl = useCallback(async (url, kindLabel) => {
        const stableUrl = String(url || '').trim();
        if (!stableUrl) return;
        const copyValue = getFullUrl(stableUrl);
        try {
            if (!navigator?.clipboard?.writeText) {
                throw new Error('clipboard unavailable');
            }
            await navigator.clipboard.writeText(copyValue);
            showSubjectNotification(t(`已复制${kindLabel}链接`, `Copied ${kindLabel} URL`), 'success');
        } catch {
            showSubjectNotification(t('复制链接失败', 'Failed to copy URL'), 'error');
        }
    }, [showSubjectNotification, t]);

    const ENTITY_MEDIA_REF_CONFIG = useMemo(() => ({
        video: {
            field: 'video_url',
            accept: 'video/*',
            desiredAssetType: 'video',
            label: t('视频参考', 'Video Ref'),
            empty: t('暂无视频参考', 'No video reference yet'),
            placeholder: t('粘贴视频链接...', 'Paste video URL...'),
        },
        audio: {
            field: 'audio_url',
            accept: 'audio/*',
            desiredAssetType: 'audio',
            label: t('音频参考', 'Audio Ref'),
            empty: t('暂无音频参考', 'No audio reference yet'),
            placeholder: t('粘贴音频链接...', 'Paste audio URL...'),
        },
    }), [t]);

    const handlePickEntityMediaRefFromLibrary = useCallback((kind) => {
        const cfg = ENTITY_MEDIA_REF_CONFIG[kind];
        if (!cfg) return;
        openMediaPicker((url) => {
            const stable = String(url || '').trim();
            if (!stable) return;
            handleFieldUpdate(cfg.field, stable);
        }, {
            entityId: viewingEntity?.id,
            desiredAssetType: cfg.desiredAssetType,
            lockAssetType: false,
            allowMultiSelect: false,
            disableShotFilter: true,
            defaultSecondaryKind: 'entity',
        });
    }, [ENTITY_MEDIA_REF_CONFIG, handleFieldUpdate, openMediaPicker, viewingEntity?.id]);

    const handleUploadEntityMediaRef = useCallback(async (kind, file) => {
        if (!file) return;
        const cfg = ENTITY_MEDIA_REF_CONFIG[kind];
        if (!cfg) return;
        setEntityMediaRefUploading(true);
        try {
            const asset = await uploadAsset(file);
            const stable = String(asset?.url || '').trim();
            if (stable) {
                handleFieldUpdate(cfg.field, stable);
            }
        } catch (e) {
            console.error(e);
            alert(t('上传参考文件失败', 'Failed to upload reference file'));
        } finally {
            setEntityMediaRefUploading(false);
        }
    }, [ENTITY_MEDIA_REF_CONFIG, handleFieldUpdate, t]);

    const applyEntityLocalPatch = useCallback((entityId, patch) => {
        const stableId = String(entityId || '').trim();
        if (!stableId || !patch || typeof patch !== 'object') return;
        const merge = (item) => (String(item?.id) === stableId ? { ...item, ...patch } : item);
        setEntities((prev) => prev.map(merge));
        setAllEntities((prev) => prev.map(merge));
        setViewingEntity((prev) => (String(prev?.id) === stableId ? { ...prev, ...patch } : prev));
        setSelectedEntity((prev) => (String(prev?.id) === stableId ? { ...prev, ...patch } : prev));
    }, []);

    const resolveMaterialSourceEntity = useCallback((entityOrId) => {
        if (entityOrId && typeof entityOrId === 'object' && entityOrId.id != null) return entityOrId;
        const stableId = String(entityOrId || '').trim();
        if (!stableId) return null;
        if (String(viewingEntity?.id) === stableId) return viewingEntity;
        if (String(selectedEntity?.id) === stableId) return selectedEntity;
        return (allEntities || []).find((item) => String(item?.id) === stableId)
            || (entities || []).find((item) => String(item?.id) === stableId)
            || null;
    }, [allEntities, entities, selectedEntity, viewingEntity]);

    const persistMaterialSourceImageUrls = useCallback(async (entityOrId, nextUrls, extraPatch = {}) => {
        const entity = resolveMaterialSourceEntity(entityOrId);
        if (!entity) return null;
        const urls = uniqueTrimmedUrls(nextUrls);
        const nextAttrs = {
            ...parseEntityCustomAttributes(entity),
            source_image_urls: urls,
            source_images_overridden: true,
        };
        const nextVisualDeps = extraPatch.visual_dependencies !== undefined
            ? extraPatch.visual_dependencies
            : entity.visual_dependencies;
        const localPatch = {
            custom_attributes: nextAttrs,
            ...(extraPatch.visual_dependencies !== undefined ? { visual_dependencies: nextVisualDeps } : {}),
        };
        applyEntityLocalPatch(entity.id, localPatch);
        if (String(entity.id) === 'new') return { ...entity, ...localPatch };
        const payload = {
            source_image_urls: urls,
            source_images_overridden: true,
        };
        if (extraPatch.visual_dependencies !== undefined) {
            payload.visual_dependencies = extraPatch.visual_dependencies;
        }
        try {
            const saved = await updateEntity(entity.id, payload);
            const merged = {
                ...entity,
                ...(saved && typeof saved === 'object' ? saved : {}),
                custom_attributes: saved?.custom_attributes ?? nextAttrs,
                visual_dependencies: saved?.visual_dependencies ?? nextVisualDeps,
            };
            applyEntityLocalPatch(entity.id, {
                custom_attributes: merged.custom_attributes,
                visual_dependencies: merged.visual_dependencies,
            });
            return merged;
        } catch (error) {
            console.error(error);
            showSubjectNotification(t('素材依赖图片保存失败', 'Failed to save material reference images'), 'error');
            return null;
        }
    }, [applyEntityLocalPatch, resolveMaterialSourceEntity, showSubjectNotification, t]);

    const commitMaterialSourceImageChange = useCallback(async (entityOrId, { oldUrl = '', newUrl = '', mode = 'replace' } = {}) => {
        const entity = resolveMaterialSourceEntity(entityOrId);
        if (!entity) return null;
        const current = listMaterialSourceImageUrls(entity, project?.global_info);
        const stableOld = String(oldUrl || '').trim();
        const stableNew = String(newUrl || '').trim();
        let nextUrls = current;
        if (mode === 'remove') {
            nextUrls = current.filter((url) => url !== stableOld);
        } else if (mode === 'add') {
            if (!stableNew) return entity;
            nextUrls = uniqueTrimmedUrls([...current, stableNew]);
        } else if (stableOld) {
            if (!stableNew) return entity;
            nextUrls = uniqueTrimmedUrls(current.map((url) => (url === stableOld ? stableNew : url)));
        } else if (stableNew) {
            nextUrls = uniqueTrimmedUrls([...current, stableNew]);
        }
        const extraPatch = {};
        if (stableOld && (mode === 'remove' || stableNew)) {
            const deps = parseVisualDependencies(entity.visual_dependencies);
            if (deps.some((dep) => dep === stableOld)) {
                extraPatch.visual_dependencies = deps
                    .map((dep) => (dep === stableOld ? (mode === 'remove' ? '' : stableNew) : dep))
                    .filter(Boolean);
            }
        }
        return persistMaterialSourceImageUrls(entity, nextUrls, extraPatch);
    }, [persistMaterialSourceImageUrls, project?.global_info, resolveMaterialSourceEntity]);

    const startMaterialSourceFileAction = useCallback((entity, mode, oldUrl = '') => {
        if (!entity?.id) return;
        materialSourceActionRef.current = {
            entityId: entity.id,
            mode,
            oldUrl: String(oldUrl || '').trim(),
        };
        materialSourceFileInputRef.current?.click();
    }, []);

    const handleMaterialSourceFileSelected = useCallback(async (event) => {
        const file = event.target.files?.[0] || null;
        const action = materialSourceActionRef.current;
        materialSourceActionRef.current = null;
        if (event.target) event.target.value = '';
        if (!file || !action?.entityId) return;
        setMaterialSourceBusy(true);
        try {
            const asset = await uploadAsset(file);
            const url = String(asset?.url || '').trim();
            if (!url) throw new Error('missing url');
            await commitMaterialSourceImageChange(action.entityId, {
                mode: action.mode,
                oldUrl: action.oldUrl,
                newUrl: url,
            });
        } catch (error) {
            console.error(error);
            showSubjectNotification(t('上传素材依赖图片失败', 'Failed to upload material reference image'), 'error');
        } finally {
            setMaterialSourceBusy(false);
        }
    }, [commitMaterialSourceImageChange, showSubjectNotification, t]);

    const handlePickMaterialSourceFromLibrary = useCallback((entity, mode, oldUrl = '') => {
        if (!entity?.id) return;
        openMediaPicker((picked) => {
            const url = String(typeof picked === 'object' ? (picked?.url || picked?.file_url) : picked || '').trim();
            if (!url) return;
            void commitMaterialSourceImageChange(entity.id, { mode, oldUrl, newUrl: url });
        }, {
            entityId: entity.id,
            desiredAssetType: 'image',
            lockAssetType: false,
            allowMultiSelect: false,
            disableShotFilter: true,
            defaultSecondaryKind: 'entity',
        });
    }, [commitMaterialSourceImageChange, openMediaPicker]);

    const renderMaterialSourceImages = (entity, wrapperClassName = '') => {
        if (!entity || !hasMaterialSourceImageContext(entity, project?.global_info)) return null;
        const urls = listMaterialSourceImageUrls(entity, project?.global_info);
        const canEdit = Boolean(entity.id);
        return (
            <div className={wrapperClassName || undefined}>
                <div className="flex items-center justify-between gap-2 mb-1">
                    <label className="text-[10px] uppercase font-bold text-muted-foreground block">{t('素材依赖图片', 'Material Reference Images')}</label>
                    {materialSourceBusy && (
                        <span className="inline-flex items-center gap-1 text-[10px] text-white/50">
                            <Loader2 className="animate-spin" size={10} />
                            {t('更新中', 'Updating')}
                        </span>
                    )}
                </div>
                <div className="flex gap-2 overflow-x-auto pb-2 custom-scrollbar">
                    {urls.map((url, idx) => (
                        <div key={`${url}-${idx}`} className="flex-shrink-0 w-28 bg-black/40 border border-white/10 rounded-lg relative">
                            <img src={getFullUrl(url)} alt={t('素材依赖图片', 'Material reference')} className="w-full h-20 object-cover rounded-t-lg" />
                            {canEdit && (
                                <>
                                    <button
                                        type="button"
                                        disabled={materialSourceBusy}
                                        title={t('移除这张素材依赖图片', 'Remove this material reference')}
                                        onClick={() => void commitMaterialSourceImageChange(entity, { mode: 'remove', oldUrl: url })}
                                        className="absolute -top-1.5 -right-1.5 z-20 h-5 w-5 rounded-full border bg-black/80 border-white/20 text-white/80 hover:text-white hover:bg-red-500/80 flex items-center justify-center shadow-sm disabled:opacity-50"
                                    >
                                        <X size={10} />
                                    </button>
                                    <div className="absolute inset-x-0 bottom-0 bg-black/70 flex gap-0.5 p-0.5">
                                        <button
                                            type="button"
                                            disabled={materialSourceBusy}
                                            title={t('从素材库替换', 'Replace from library')}
                                            onClick={() => handlePickMaterialSourceFromLibrary(entity, 'replace', url)}
                                            className="flex-1 px-0.5 py-0.5 rounded bg-white/10 hover:bg-white/20 text-[9px] font-bold text-white inline-flex items-center justify-center gap-0.5 disabled:opacity-50"
                                        >
                                            <FolderOpen size={9} /> {t('库', 'Lib')}
                                        </button>
                                        <button
                                            type="button"
                                            disabled={materialSourceBusy}
                                            title={t('上传替换', 'Upload to replace')}
                                            onClick={() => startMaterialSourceFileAction(entity, 'replace', url)}
                                            className="flex-1 px-0.5 py-0.5 rounded bg-white/10 hover:bg-white/20 text-[9px] font-bold text-white inline-flex items-center justify-center gap-0.5 disabled:opacity-50"
                                        >
                                            <RefreshCw size={9} /> {t('替换', 'Replace')}
                                        </button>
                                    </div>
                                </>
                            )}
                        </div>
                    ))}
                    {canEdit && (
                        <div className="flex-shrink-0 w-28 h-20 bg-black/20 border border-dashed border-white/15 rounded-lg flex flex-col items-center justify-center gap-1 p-1">
                            <button
                                type="button"
                                disabled={materialSourceBusy}
                                onClick={() => handlePickMaterialSourceFromLibrary(entity, 'add')}
                                className="w-full px-1 py-0.5 rounded bg-white/10 hover:bg-white/20 text-[10px] font-bold text-white inline-flex items-center justify-center gap-0.5 disabled:opacity-50"
                            >
                                <FolderOpen size={10} /> {t('素材库', 'Library')}
                            </button>
                            <button
                                type="button"
                                disabled={materialSourceBusy}
                                onClick={() => startMaterialSourceFileAction(entity, 'add')}
                                className="w-full px-1 py-0.5 rounded bg-white/10 hover:bg-white/20 text-[10px] font-bold text-white inline-flex items-center justify-center gap-0.5 disabled:opacity-50"
                            >
                                <Plus size={10} /> {t('上传', 'Upload')}
                            </button>
                        </div>
                    )}
                </div>
                {urls.length === 0 && (
                    <div className="text-[10px] text-white/40 -mt-1">{t('暂无素材依赖图片，可从素材库选择或上传替换。', 'No material references yet. Pick from the library or upload.')}</div>
                )}
            </div>
        );
    };

    const persistEntityRefAudioPrompt = useCallback((nextPrompt) => {
        const stablePrompt = String(nextPrompt || '');
        setEntityRefAudioPrompt(stablePrompt);
        const currentEntityKey = String(viewingEntity?.id || '').trim();
        if (!currentEntityKey) return;
        setEntityRefAudioPromptByEntity((prev) => ({ ...prev, [currentEntityKey]: stablePrompt }));
    }, [viewingEntity?.id]);

    const persistEntityRefAudioProfile = useCallback((nextProfile) => {
        const currentEntityKey = String(viewingEntity?.id || '').trim();
        if (!currentEntityKey) return;
        setEntityRefAudioProfileByEntity((prev) => ({
            ...prev,
            [currentEntityKey]: {
                identity: String(nextProfile?.identity || '').trim(),
                tone: String(nextProfile?.tone || '').trim(),
                pace: String(nextProfile?.pace || '').trim(),
                emotion: String(nextProfile?.emotion || '').trim(),
            },
        }));
    }, [viewingEntity?.id]);

    const collectEntityRefAudioSunoSettings = useCallback(() => ({
        customMode: Boolean(entityRefAudioSunoCustomMode),
        instrumental: Boolean(entityRefAudioSunoInstrumental),
        suno_model: String(entityRefAudioSunoModel || 'V4').trim() || 'V4',
        suno_style: String(entityRefAudioSunoStyle || 'Classical').trim() || 'Classical',
        suno_title: String(entityRefAudioSunoTitle || '').trim(),
        negativeTags: String(entityRefAudioSunoNegativeTags || '').trim(),
        vocalGender: String(entityRefAudioSunoVocalGender || 'm').trim() || 'm',
        styleWeight: Number(entityRefAudioSunoStyleWeight ?? 0.65),
        weirdnessConstraint: Number(entityRefAudioSunoWeirdness ?? 0.65),
        audioWeight: Number(entityRefAudioSunoAudioWeight ?? 0.65),
        personaId: String(entityRefAudioSunoPersonaId || '').trim(),
        personaModel: String(entityRefAudioSunoPersonaModel || '').trim(),
    }), [
        entityRefAudioSunoAudioWeight,
        entityRefAudioSunoCustomMode,
        entityRefAudioSunoInstrumental,
        entityRefAudioSunoModel,
        entityRefAudioSunoNegativeTags,
        entityRefAudioSunoPersonaId,
        entityRefAudioSunoPersonaModel,
        entityRefAudioSunoStyle,
        entityRefAudioSunoStyleWeight,
        entityRefAudioSunoTitle,
        entityRefAudioSunoVocalGender,
        entityRefAudioSunoWeirdness,
    ]);

    const persistEntityRefAudioSuno = useCallback((nextSuno) => {
        const currentEntityKey = String(viewingEntity?.id || '').trim();
        if (!currentEntityKey) return;
        setEntityRefAudioSunoByEntity((prev) => ({
            ...prev,
            [currentEntityKey]: {
                customMode: nextSuno?.customMode !== false,
                instrumental: nextSuno?.instrumental !== false,
                suno_model: String(nextSuno?.suno_model || 'V4').trim() || 'V4',
                suno_style: String(nextSuno?.suno_style || 'Classical').trim() || 'Classical',
                suno_title: String(nextSuno?.suno_title || '').trim(),
                negativeTags: String(nextSuno?.negativeTags || '').trim(),
                vocalGender: String(nextSuno?.vocalGender || 'm').trim() || 'm',
                styleWeight: Number(nextSuno?.styleWeight ?? 0.65),
                weirdnessConstraint: Number(nextSuno?.weirdnessConstraint ?? 0.65),
                audioWeight: Number(nextSuno?.audioWeight ?? 0.65),
                personaId: String(nextSuno?.personaId || '').trim(),
                personaModel: String(nextSuno?.personaModel || '').trim(),
            },
        }));
    }, [viewingEntity?.id]);

    const handleRegenerateEntityRefAudioPrompt = useCallback(() => {
        const nextProfile = {
            identity: String(entityRefAudioIdentity || '').trim(),
            tone: String(entityRefAudioTone || '').trim(),
            pace: String(entityRefAudioPace || '').trim(),
            emotion: String(entityRefAudioEmotion || '').trim(),
        };
        persistEntityRefAudioProfile(nextProfile);
        const nextSuno = collectEntityRefAudioSunoSettings();
        persistEntityRefAudioSuno(nextSuno);
        const nextPrompt = entityRefAudioGenMode === 'suno'
            ? buildDefaultEntityRefAudioSunoPrompt(viewingEntity, nextProfile, nextSuno)
            : buildDefaultEntityRefAudioPrompt(viewingEntity, nextProfile);
        persistEntityRefAudioPrompt(nextPrompt);
        showSubjectNotification(
            entityRefAudioGenMode === 'suno'
                ? t('已按当前 Suno 参数重建参考文案。', 'Reference prompt rebuilt from current Suno parameters.')
                : t('已按当前配音要素重建参考文案。', 'Reference prompt rebuilt from current dubbing parameters.'),
            'success'
        );
    }, [buildDefaultEntityRefAudioPrompt, buildDefaultEntityRefAudioSunoPrompt, collectEntityRefAudioSunoSettings, entityRefAudioEmotion, entityRefAudioGenMode, entityRefAudioIdentity, entityRefAudioPace, entityRefAudioTone, persistEntityRefAudioProfile, persistEntityRefAudioPrompt, persistEntityRefAudioSuno, showSubjectNotification, t, viewingEntity]);

    const extractGeneratedAudioUrl = useCallback((payload) => {
        const visited = new Set();
        const queue = [payload];
        const directKeys = ['url', 'audio_url', 'audioUrl', 'result_url', 'resultUrl', 'voice_url', 'file_url', 'fileUrl'];

        while (queue.length > 0) {
            const current = queue.shift();
            if (!current || typeof current !== 'object') continue;
            if (visited.has(current)) continue;
            visited.add(current);

            for (const key of directKeys) {
                const candidate = String(current?.[key] || '').trim();
                if (candidate) return candidate;
            }

            const candidateList = Array.isArray(current?.urls) ? current.urls : [];
            for (const item of candidateList) {
                const candidate = String(item || '').trim();
                if (candidate) return candidate;
            }

            const nestedKeys = ['data', 'result', 'output', 'metadata', 'raw', 'payload'];
            for (const key of nestedKeys) {
                const next = current?.[key];
                if (next && typeof next === 'object') queue.push(next);
            }
        }
        return '';
    }, []);

    const handleGenerateEntityReferenceAudio = useCallback(async (sourceTab = 'audio') => {
        const stablePrompt = String(entityRefAudioPrompt || '').trim();
        if (!stablePrompt) {
            alert(t('请先输入参考音频文案。', 'Please enter reference audio text first.'));
            return;
        }

        const stableTab = sourceTab === 'video' ? 'video' : 'audio';
        const functionName = String(entityRefAudioFunctionByTab?.[stableTab] || '').trim() || (stableTab === 'video' ? 'generate_entity_reference_audio_video' : 'generate_entity_reference_audio_audio');
        const selectedSystemApiId = Number(localStorage.getItem(`func_api_${functionName}`) || 0) || null;
        const nextSuno = collectEntityRefAudioSunoSettings();
        persistEntityRefAudioSuno(nextSuno);

        setIsGeneratingEntityRefAudio(true);
        try {
            const voiceOptions = {
                function_name: functionName,
                asset_type: 'subject',
                ...(selectedSystemApiId ? { system_api_id: selectedSystemApiId } : {}),
                ...(projectId ? { project_id: projectId } : {}),
                ...(viewingEntity?.id ? { entity_id: viewingEntity.id } : {}),
            };
            if (entityRefAudioGenMode === 'suno') {
                Object.assign(voiceOptions, {
                    customMode: nextSuno.customMode,
                    custom_mode: nextSuno.customMode,
                    instrumental: nextSuno.instrumental,
                    suno_model: nextSuno.suno_model,
                    suno_style: nextSuno.suno_style,
                    suno_title: nextSuno.suno_title || `${String(viewingEntity?.name || 'Entity').trim()} Reference Theme`,
                    negativeTags: nextSuno.negativeTags,
                    negative_tags: nextSuno.negativeTags,
                    vocalGender: nextSuno.vocalGender,
                    vocal_gender: nextSuno.vocalGender,
                    styleWeight: nextSuno.styleWeight,
                    style_weight: nextSuno.styleWeight,
                    weirdnessConstraint: nextSuno.weirdnessConstraint,
                    weirdness_constraint: nextSuno.weirdnessConstraint,
                    audioWeight: nextSuno.audioWeight,
                    audio_weight: nextSuno.audioWeight,
                    ...(nextSuno.personaId ? { personaId: nextSuno.personaId, persona_id: nextSuno.personaId } : {}),
                    ...(nextSuno.personaModel ? { personaModel: nextSuno.personaModel, persona_model: nextSuno.personaModel } : {}),
                });
            }

            const result = await generateVoice(stablePrompt, null, null, voiceOptions);

            const nextAudioUrl = extractGeneratedAudioUrl(result);
            if (!nextAudioUrl) {
                throw new Error(t('返回结果中未找到音频链接', 'No audio URL found in response'));
            }

            handleFieldUpdate('audio_url', nextAudioUrl);
            showSubjectNotification(t('参考音频生成成功，已自动回填。', 'Reference audio generated and saved to audio URL.'), 'success');
        } catch (e) {
            console.error(e);
            const detail = e?.response?.data?.detail || e?.message || String(e);
            showSubjectNotification(`${t('参考音频生成失败：', 'Reference audio generation failed: ')}${detail}`, 'error');
        } finally {
            setIsGeneratingEntityRefAudio(false);
        }
    }, [collectEntityRefAudioSunoSettings, entityRefAudioFunctionByTab, entityRefAudioGenMode, entityRefAudioPrompt, extractGeneratedAudioUrl, handleFieldUpdate, persistEntityRefAudioSuno, projectId, showSubjectNotification, t, viewingEntity?.id, viewingEntity?.name]);

    const renderEntityRefAudioGenerationPanel = useCallback((sourceTab = 'audio') => {
        const tabKey = sourceTab === 'video' ? 'video' : 'audio';
        const functionName = entityRefAudioFunctionByTab?.[tabKey] || (tabKey === 'video' ? 'generate_entity_reference_audio_video' : 'generate_entity_reference_audio_audio');
        const updateSuno = (patch) => {
            const merged = { ...collectEntityRefAudioSunoSettings(), ...patch };
            if (patch.suno_model !== undefined) setEntityRefAudioSunoModel(String(patch.suno_model || 'V4'));
            if (patch.suno_style !== undefined) setEntityRefAudioSunoStyle(String(patch.suno_style || 'Classical'));
            if (patch.suno_title !== undefined) setEntityRefAudioSunoTitle(String(patch.suno_title || ''));
            if (patch.customMode !== undefined) setEntityRefAudioSunoCustomMode(Boolean(patch.customMode));
            if (patch.instrumental !== undefined) setEntityRefAudioSunoInstrumental(Boolean(patch.instrumental));
            if (patch.negativeTags !== undefined) setEntityRefAudioSunoNegativeTags(String(patch.negativeTags || ''));
            if (patch.vocalGender !== undefined) setEntityRefAudioSunoVocalGender(String(patch.vocalGender || 'm'));
            if (patch.styleWeight !== undefined) setEntityRefAudioSunoStyleWeight(Number(patch.styleWeight));
            if (patch.weirdnessConstraint !== undefined) setEntityRefAudioSunoWeirdness(Number(patch.weirdnessConstraint));
            if (patch.audioWeight !== undefined) setEntityRefAudioSunoAudioWeight(Number(patch.audioWeight));
            if (patch.personaId !== undefined) setEntityRefAudioSunoPersonaId(String(patch.personaId || ''));
            if (patch.personaModel !== undefined) setEntityRefAudioSunoPersonaModel(String(patch.personaModel || ''));
            persistEntityRefAudioSuno(merged);
        };

        return (
            <div className="space-y-2 pt-2 border-t border-white/5">
                <div className="flex flex-wrap items-center gap-2">
                    <div className="text-[10px] font-bold uppercase text-muted-foreground">
                        {t('参考音频生成', 'Reference Audio Generation')}
                    </div>
                    <select
                        value={entityRefAudioGenMode}
                        onChange={(e) => {
                            const nextMode = String(e.target.value || '').trim() === 'tts' ? 'tts' : 'suno';
                            setEntityRefAudioGenMode(nextMode);
                        }}
                        className="rounded border border-white/15 bg-black/40 px-2 py-1 text-[10px] text-white outline-none focus:border-primary/50"
                        title={t('生成模式', 'Generation mode')}
                    >
                        {ENTITY_REF_AUDIO_GEN_MODE_OPTIONS.map((opt) => (
                            <option key={`${tabKey}-mode-${opt.value}`} value={opt.value}>{opt.label}</option>
                        ))}
                    </select>
                    <select
                        value={functionName}
                        onChange={(e) => {
                            const next = String(e.target.value || '').trim() || functionName;
                            setEntityRefAudioFunctionByTab((prev) => ({ ...prev, [tabKey]: next }));
                        }}
                        className="rounded border border-white/15 bg-black/40 px-2 py-1 text-[10px] text-white outline-none focus:border-primary/50"
                        title={t('选择生成参考音频所用路由', 'Select function route for reference audio generation')}
                    >
                        {ENTITY_REF_AUDIO_FUNCTION_OPTIONS.map((opt) => (
                            <option key={`${tabKey}-${opt.value}`} value={opt.value}>{opt.label}</option>
                        ))}
                    </select>
                    <FunctionApiSelector
                        functionName={functionName}
                        configs={functionApiConfigs}
                        label={t('功能API: ', 'Function API: ')}
                    />
                </div>
                <textarea
                    value={entityRefAudioPrompt}
                    onChange={(e) => persistEntityRefAudioPrompt(e.target.value)}
                    placeholder={entityRefAudioGenMode === 'suno'
                        ? t('输入 Suno 音乐描述（将写入 audio_url）...', 'Enter Suno music description (result will fill audio_url)...')
                        : t('输入要生成音频的文案（将写入音频链接）...', 'Enter text for reference audio generation (result will fill audio URL)...')}
                    className="w-full min-h-[74px] bg-black/40 border border-white/10 rounded px-2 py-2 text-xs text-white focus:border-primary/50 outline-none resize-y"
                />
                {entityRefAudioGenMode === 'suno' ? (
                    <div className="space-y-2 rounded border border-white/10 bg-black/20 p-2">
                        <div className="text-[10px] font-bold uppercase text-muted-foreground">{t('Suno 参数', 'Suno Parameters')}</div>
                        <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
                            <select
                                value={entityRefAudioSunoModel}
                                onChange={(e) => updateSuno({ suno_model: e.target.value })}
                                className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50"
                                title={t('Suno 模型版本', 'Suno model version')}
                            >
                                {ENTITY_REF_AUDIO_SUNO_MODEL_OPTIONS.map((opt) => (
                                    <option key={`${tabKey}-suno-model-${opt.value}`} value={opt.value}>{opt.label}</option>
                                ))}
                            </select>
                            <select
                                value={entityRefAudioSunoStyle}
                                onChange={(e) => updateSuno({ suno_style: e.target.value })}
                                className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50"
                                title={t('音乐风格', 'Music style')}
                            >
                                {ENTITY_REF_AUDIO_SUNO_STYLE_OPTIONS.map((opt) => (
                                    <option key={`${tabKey}-suno-style-${opt.value}`} value={opt.value}>{opt.label}</option>
                                ))}
                            </select>
                            <input
                                type="text"
                                value={entityRefAudioSunoTitle}
                                onChange={(e) => updateSuno({ suno_title: e.target.value })}
                                placeholder={t('曲目标题', 'Track title')}
                                className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50 placeholder:text-white/30 md:col-span-2"
                            />
                            <label className="inline-flex items-center gap-1.5 text-xs text-white/80">
                                <input type="checkbox" checked={entityRefAudioSunoCustomMode} onChange={(e) => updateSuno({ customMode: e.target.checked })} />
                                customMode
                            </label>
                            <label className="inline-flex items-center gap-1.5 text-xs text-white/80">
                                <input type="checkbox" checked={entityRefAudioSunoInstrumental} onChange={(e) => updateSuno({ instrumental: e.target.checked })} />
                                {t('纯音乐', 'Instrumental')}
                            </label>
                            {!entityRefAudioSunoInstrumental && (
                                <select
                                    value={entityRefAudioSunoVocalGender}
                                    onChange={(e) => updateSuno({ vocalGender: e.target.value })}
                                    className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50"
                                    title={t('人声性别', 'Vocal gender')}
                                >
                                    <option value="m">{t('男声', 'Male')}</option>
                                    <option value="f">{t('女声', 'Female')}</option>
                                </select>
                            )}
                            <input
                                type="text"
                                value={entityRefAudioSunoNegativeTags}
                                onChange={(e) => updateSuno({ negativeTags: e.target.value })}
                                placeholder={t('负面标签（逗号分隔）', 'Negative tags (comma-separated)')}
                                className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50 placeholder:text-white/30 md:col-span-2"
                            />
                            <input
                                type="text"
                                value={entityRefAudioSunoPersonaId}
                                onChange={(e) => updateSuno({ personaId: e.target.value })}
                                placeholder="personaId"
                                className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50 placeholder:text-white/30"
                            />
                            <input
                                type="text"
                                value={entityRefAudioSunoPersonaModel}
                                onChange={(e) => updateSuno({ personaModel: e.target.value })}
                                placeholder="personaModel"
                                className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50 placeholder:text-white/30"
                            />
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                            <label className="text-[10px] text-white/70">
                                styleWeight ({entityRefAudioSunoStyleWeight.toFixed(2)})
                                <input type="range" min="0" max="1" step="0.01" value={entityRefAudioSunoStyleWeight} onChange={(e) => updateSuno({ styleWeight: Number(e.target.value) })} className="w-full" />
                            </label>
                            <label className="text-[10px] text-white/70">
                                weirdnessConstraint ({entityRefAudioSunoWeirdness.toFixed(2)})
                                <input type="range" min="0" max="1" step="0.01" value={entityRefAudioSunoWeirdness} onChange={(e) => updateSuno({ weirdnessConstraint: Number(e.target.value) })} className="w-full" />
                            </label>
                            <label className="text-[10px] text-white/70">
                                audioWeight ({entityRefAudioSunoAudioWeight.toFixed(2)})
                                <input type="range" min="0" max="1" step="0.01" value={entityRefAudioSunoAudioWeight} onChange={(e) => updateSuno({ audioWeight: Number(e.target.value) })} className="w-full" />
                            </label>
                        </div>
                    </div>
                ) : (
                    <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
                        <input
                            type="text"
                            value={entityRefAudioIdentity}
                            onChange={(e) => {
                                const next = e.target.value;
                                setEntityRefAudioIdentity(next);
                                persistEntityRefAudioProfile({
                                    identity: next,
                                    tone: entityRefAudioTone,
                                    pace: entityRefAudioPace,
                                    emotion: entityRefAudioEmotion,
                                });
                            }}
                            placeholder={t('身份角色（如：守夜人）', 'Identity/role (e.g. night watchman)')}
                            className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50 placeholder:text-white/30"
                        />
                        <select value={entityRefAudioTone} onChange={(e) => {
                            const next = String(e.target.value || '').trim();
                            setEntityRefAudioTone(next);
                            persistEntityRefAudioProfile({ identity: entityRefAudioIdentity, tone: next, pace: entityRefAudioPace, emotion: entityRefAudioEmotion });
                        }} className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50">
                            {ENTITY_REF_AUDIO_TONE_OPTIONS.map((opt) => (
                                <option key={`${tabKey}-tone-${opt.value}`} value={opt.value}>{opt.label}</option>
                            ))}
                        </select>
                        <select value={entityRefAudioPace} onChange={(e) => {
                            const next = String(e.target.value || '').trim();
                            setEntityRefAudioPace(next);
                            persistEntityRefAudioProfile({ identity: entityRefAudioIdentity, tone: entityRefAudioTone, pace: next, emotion: entityRefAudioEmotion });
                        }} className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50">
                            {ENTITY_REF_AUDIO_PACE_OPTIONS.map((opt) => (
                                <option key={`${tabKey}-pace-${opt.value}`} value={opt.value}>{opt.label}</option>
                            ))}
                        </select>
                        <select value={entityRefAudioEmotion} onChange={(e) => {
                            const next = String(e.target.value || '').trim();
                            setEntityRefAudioEmotion(next);
                            persistEntityRefAudioProfile({ identity: entityRefAudioIdentity, tone: entityRefAudioTone, pace: entityRefAudioPace, emotion: next });
                        }} className="rounded border border-white/15 bg-black/40 px-2 py-1.5 text-xs text-white outline-none focus:border-primary/50">
                            {ENTITY_REF_AUDIO_EMOTION_OPTIONS.map((opt) => (
                                <option key={`${tabKey}-emotion-${opt.value}`} value={opt.value}>{opt.label}</option>
                            ))}
                        </select>
                    </div>
                )}
                <div className="flex justify-end gap-2">
                    <button type="button" onClick={() => handleRegenerateEntityRefAudioPrompt()} className="px-3 py-1.5 rounded text-xs font-bold bg-white/10 hover:bg-white/20 text-white">
                        {t('按参数重建文案', 'Rebuild Prompt by Params')}
                    </button>
                    <button
                        type="button"
                        disabled={isGeneratingEntityRefAudio}
                        onClick={() => void handleGenerateEntityReferenceAudio(tabKey)}
                        className="px-3 py-1.5 rounded text-xs font-bold bg-primary text-black hover:brightness-110 disabled:opacity-60 disabled:cursor-not-allowed inline-flex items-center gap-1"
                    >
                        {isGeneratingEntityRefAudio ? <RefreshCw size={12} className="animate-spin" /> : <Sparkles size={12} />}
                        {isGeneratingEntityRefAudio ? t('生成中...', 'Generating...') : t('生成参考音频', 'Generate Reference Audio')}
                    </button>
                </div>
            </div>
        );
    }, [
        ENTITY_REF_AUDIO_EMOTION_OPTIONS,
        ENTITY_REF_AUDIO_FUNCTION_OPTIONS,
        ENTITY_REF_AUDIO_GEN_MODE_OPTIONS,
        ENTITY_REF_AUDIO_PACE_OPTIONS,
        ENTITY_REF_AUDIO_SUNO_MODEL_OPTIONS,
        ENTITY_REF_AUDIO_SUNO_STYLE_OPTIONS,
        ENTITY_REF_AUDIO_TONE_OPTIONS,
        collectEntityRefAudioSunoSettings,
        entityRefAudioEmotion,
        entityRefAudioFunctionByTab,
        entityRefAudioGenMode,
        entityRefAudioIdentity,
        entityRefAudioPace,
        entityRefAudioPrompt,
        entityRefAudioSunoAudioWeight,
        entityRefAudioSunoCustomMode,
        entityRefAudioSunoInstrumental,
        entityRefAudioSunoModel,
        entityRefAudioSunoNegativeTags,
        entityRefAudioSunoPersonaId,
        entityRefAudioSunoPersonaModel,
        entityRefAudioSunoStyle,
        entityRefAudioSunoStyleWeight,
        entityRefAudioSunoTitle,
        entityRefAudioSunoVocalGender,
        entityRefAudioSunoWeirdness,
        entityRefAudioTone,
        functionApiConfigs,
        handleGenerateEntityReferenceAudio,
        handleRegenerateEntityRefAudioPrompt,
        isGeneratingEntityRefAudio,
        persistEntityRefAudioProfile,
        persistEntityRefAudioPrompt,
        persistEntityRefAudioSuno,
        t,
    ]);

    // Helper: Commit Create (Save manually)
    const handleCommitCreate = async () => {
        if (!viewingEntity || !viewingEntity.name) {
            alert("Name is required");
            return;
        }
        try {
            // Must clone and remove the 'new' ID
            const payload = { ...viewingEntity };
            delete payload.id; 
            payload.episode_id = currentEpisode?.id || undefined;
            
            const newEnt = await createEntity(projectId, payload);
            
            // Update local state with real object (and real ID)
            setAllEntities(prev => [...prev, newEnt]);
            
            // If current tab matches, show it
            if (newEnt.type === subTab) {
                setEntities(prev => [...prev, newEnt]);
            }
            
            // Switch view to the real entity (no longer 'new')
            setViewingEntity(newEnt);
            alert("Subject Created Successfully!");
        } catch (e) {
            console.error(e);
            alert("Failed to create subject: " + e.message);
        }
    };


    // Delete Entity
    const handleDeleteEntity = async (e, entity) => {
        e.stopPropagation();
        if (!await confirmUiMessage(`Are you sure you want to delete ${entity.name}?`)) return;
        try {
            await deleteEntity(entity.id);
            loadEntities();
            if (viewingEntity?.id === entity.id) setViewingEntity(null);
        } catch (e) {
            console.error(e);
            alert(`Failed to delete entity: ${e?.message || 'Unknown error'}`);
        }
    };

    const handleBackfillEpisodeMediaFromLibrary = async () => {
        if (!projectId || !currentEpisode?.id) {
            alert(t('请先选择分集。', 'Select an episode first.'));
            return;
        }
        if (!await confirmUiMessage(t(
            '将从素材库为当前分集中缺失图片/视频/音频链接的主体与分镜，关联生成时间最近的素材。已有链接不会被覆盖。确定继续？',
            'This will link the most recently generated library assets to subjects and shots in the current episode that are missing image/video/audio URLs. Existing links will not be overwritten. Continue?'
        ))) return;

        setIsBackfillingEpisodeMedia(true);
        try {
            const res = await backfillEpisodeMediaFromLibrary(projectId, currentEpisode.id, {
                include_shots: true,
                include_entities: true,
                limit: 10000,
                overwrite_existing: true,
            });
            const updatedEntities = Number(res?.updated_entities || 0);
            const updatedShots = Number(res?.updated_shots || 0);
            const boundEntities = Number(res?.bound_entities || 0);
            const boundShots = Number(res?.bound_shots || 0);
            if (updatedEntities > 0) {
                await loadEntities();
            }
            onLog?.(
                t(
                    `素材库回填完成：更新主体 ${updatedEntities} 个、分镜 ${updatedShots} 个（匹配 ${boundEntities + boundShots} 处空链接）。`,
                    `Library backfill done: updated ${updatedEntities} subjects, ${updatedShots} shots (${boundEntities + boundShots} empty slots matched).`
                ),
                updatedEntities > 0 || updatedShots > 0 ? 'success' : 'info',
            );
            if (updatedEntities === 0 && updatedShots === 0) {
                showSubjectNotification(
                    t('未找到可回填的素材链接。请确认当前分集与素材库分集一致，并重载后端后再试。', 'No library assets found to backfill missing links. Confirm the current episode matches the assets library episode, then reload the backend and retry.'),
                    'warning',
                );
            }
        } catch (e) {
            console.error(e);
            const detail = e?.response?.data?.detail || e?.message || 'unknown error';
            const status = e?.response?.status;
            if (status === 405) {
                onLog?.(t('素材库回填接口未加载，请重启后端服务后再试。', 'Library backfill API is not loaded. Please restart the backend and retry.'), 'error');
            } else {
                onLog?.(t(`素材库回填失败：${detail}`, `Library backfill failed: ${detail}`), 'error');
            }
        } finally {
            setIsBackfillingEpisodeMedia(false);
        }
    };

    const handleDeleteAllEntities = async (subjectType = null) => {
        if (!currentEpisode?.id) {
            alert(t('请先选择分集后再清空该分集的主体库。', 'Select an episode before clearing its subject library.'));
            return;
        }
        
        let confirmMsg = t(
            '警告：将删除当前分集下的全部主体/实体（软删除，可从数据库恢复）。确定继续？',
            'WARNING: This will delete ALL subjects/entities in the current episode (soft delete). Continue?'
        );
        
        if (subjectType === 'environment_main') {
            const currentEpisodeId = String(currentEpisode.id || '').trim();
            const mainEnvCount = (allEntities || []).filter((entity) => (
                String(entity?.episode_id || '').trim() === currentEpisodeId
                && isReusableMainEnvironmentAsset(entity)
            )).length;
            if (mainEnvCount <= 0) {
                alert(t('当前分集没有可删除的主环境。', 'No main environments to delete in this episode.'));
                return;
            }
            confirmMsg = t(
                `警告：将删除当前分集下的 ${mainEnvCount} 个主环境（不含角度/状态衍生环境，软删除）。确定继续？`,
                `WARNING: This will delete ${mainEnvCount} main environment(s) in the current episode (derived angle/state ENVs are kept; soft delete). Continue?`
            );
        } else if (subjectType) {
            const typesZh = {
                character: '角色',
                environment: '环境',
                prop: '道具',
                cover_poster: '海报'
            };
            const typesEn = {
                character: 'Characters',
                environment: 'Environments',
                prop: 'Props',
                cover_poster: 'Posters'
            };
            confirmMsg = t(
                `警告：将删除当前分集下的全部${typesZh[subjectType] || subjectType}（软删除）。确定继续？`,
                `WARNING: This will delete ALL ${typesEn[subjectType] || subjectType} in the current episode (soft delete). Continue?`
            );
        }

        if (!await confirmUiMessage(confirmMsg)) return;
        try {
            await deleteAllEntities(projectId, currentEpisode.id, subjectType);
            loadEntities();
            setViewingEntity(null);
            setRefImage(null);
        } catch (e) {
            console.error(e);
            alert(`Failed to delete entities: ${e?.message || 'Unknown error'}`);
        }
    };

    function inferPreferredAssetImageType(entity) {
        const entityId = String(entity?.id || '').trim();
        const entityFromTable = entityId
            ? (allEntities || []).find((item) => String(item?.id || '').trim() === entityId)
            : null;

        const candidates = [
            entityFromTable?.type,
            entityFromTable?.entity_type,
            entityFromTable?.subject_type,
            entity?.type,
            entity?.entity_type,
            entity?.subject_type,
            entity?.category,
            subTab,
        ];
        for (const candidate of candidates) {
            const normalized = normalizeEntityAssetType(candidate || '');
            if (normalized !== 'all') return normalized;
        }
        return 'all';
    }
    
    // Open Image Modal
    const handleOpenImageModal = (entity, defaultTab = 'library') => {
        if (defaultTab !== 'generate' && isSubjectImageActionLocked(entity)) {
            notifySubjectImageActionLocked(entity);
            return;
        }
        setSelectedEntity(entity);
        setImageModalTab(defaultTab); // This might cause render before prompt is set?
        setImageSelectAction('direct_use');
        setTempPromptSubmitLang('');
        setShowPromptLangMenu(false);
        setAssetKeyword('');
        const currentEpisodeId = String(currentEpisode?.id || entity?.episode_id || '').trim();
        setAssetEpisodeFilter(currentEpisodeId ? `ep:${currentEpisodeId}` : 'all');
        const preferredType = inferPreferredAssetImageType(entity);
        setAssetImageTypeFilter(preferredType !== 'all' ? preferredType : 'all');
        if (onLog) {
            const entityFromTable = (allEntities || []).find((item) => String(item?.id || '').trim() === String(entity?.id || '').trim());
            onLog(
                `Asset picker defaults: entity=${entity?.name || entity?.name_en || entity?.id}, raw_type=${String(entity?.type || entity?.entity_type || entity?.subject_type || '').trim() || 'N/A'}, table_type=${String(entityFromTable?.type || entityFromTable?.entity_type || entityFromTable?.subject_type || '').trim() || 'N/A'}, preferred_type=${preferredType}, episode_filter=${currentEpisodeId ? `ep:${currentEpisodeId}` : 'all'}`,
                'process'
            );
        }
        setAssetNameFilter('');
        setIncludeHistoricalEpisodeAssets(false);
        const currentProjectKey = String(projectId || '').trim();
        setAssetProjectFilter(currentProjectKey || 'all');
        
        const cnPrompt = buildProcessedEntityPrompt(entity, 'cn');
        const enPrompt = buildProcessedEntityPrompt(entity, 'en');

        setPromptDrafts({ cn: cnPrompt, en: enPrompt });
        setPrompt(cnPrompt);
        setShowImageModal(true); // Show AFTER setting everything

        setRefImage(null);
        setRefSelectionMode(null); 
        loadAssets({ includeHistoricalEpisodeAssets: false });
    };

    useEffect(() => {
        if (!showImageModal || imageModalTab !== 'generate') return;
        const currentDraft = String(promptDrafts?.cn || '').trim();
        setPrompt(currentDraft);
    }, [imageModalTab, showImageModal, promptDrafts]);

    useEffect(() => {
        if (!showImageModal) return;
        if (!selectedEntity?.id) return;
        if (!isSubjectImageActionLocked(selectedEntity)) return;
        if (imageModalTab === 'generate') return;
        setImageModalTab('generate');
    }, [imageModalTab, isSubjectImageActionLocked, selectedEntity, showImageModal]);

    useEffect(() => {
        if (!showImageModal) return;
        loadAssets();
    }, [showImageModal, loadAssets]);

    const activeAssetLibraryEntity = useMemo(() => {
        if (showImageModal) return selectedEntity;
        if (refSelectionMode === 'assets') return viewingEntity;
        return selectedEntity || viewingEntity || null;
    }, [refSelectionMode, selectedEntity, showImageModal, viewingEntity]);

    useEffect(() => {
        if (!showImageModal && refSelectionMode !== 'assets') {
            assetLibraryContextResetRef.current = '';
            return;
        }
        const currentEpisodeId = String(currentEpisode?.id || activeAssetLibraryEntity?.episode_id || '').trim();
        const resetKey = [
            showImageModal ? 'image-modal' : 'design-ref-assets',
            String(activeAssetLibraryEntity?.id || '').trim(),
            currentEpisodeId,
        ].join('::');
        if (assetLibraryContextResetRef.current === resetKey) return;
        assetLibraryContextResetRef.current = resetKey;
        
        const preferredType = inferPreferredAssetImageType(activeAssetLibraryEntity);
        const desiredType = preferredType !== 'all' ? preferredType : 'all';

        setAssetEpisodeFilter(currentEpisodeId ? `ep:${currentEpisodeId}` : 'all');
        setAssetImageTypeFilter(desiredType);
        setIncludeHistoricalEpisodeAssets(false);
        setAssetNameFilter('');
        loadAssets({ includeHistoricalEpisodeAssets: false });
        // Intentionally depend on entity id, not the whole allEntities array — otherwise every
        // image bind rewrites filters and reloads assets while the card is trying to refresh.
    }, [activeAssetLibraryEntity?.id, activeAssetLibraryEntity?.episode_id, activeAssetLibraryEntity?.type, currentEpisode?.id, refSelectionMode, showImageModal, loadAssets]);

    useEffect(() => {
        if (refSelectionMode !== 'assets') return;
        if (assets.length > 0) return; // already loaded
        loadAssets();
    }, [refSelectionMode, assets.length, loadAssets]);

    const getAssetMeta = useCallback((asset) => {
        if (!asset || typeof asset !== 'object') return {};
        let meta = asset.meta_info;
        for (let i = 0; i < 3; i += 1) {
            if (typeof meta !== 'string') break;
            const text = meta.trim();
            if (!text) {
                meta = {};
                break;
            }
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
                if (typeof v === 'object' && !Array.isArray(v)) {
                    visit(v);
                    return;
                }
                if (!(k in merged)) merged[k] = v;
            });
        };
        visit(meta);
        return merged;
    }, []);

    const pickAssetMetaValue = useCallback((meta, keys = []) => {
        if (!meta || typeof meta !== 'object') return '';
        const toKey = (value) => String(value || '').trim().toLowerCase().replace(/[^a-z0-9]/g, '');
        const lookup = {};
        Object.entries(meta).forEach(([k, v]) => {
            if (v === null || v === undefined) return;
            lookup[toKey(k)] = v;
        });
        for (const key of keys) {
            const stable = toKey(key);
            if (!stable) continue;
            const raw = lookup[stable];
            const text = String(raw || '').trim();
            if (!text) continue;
            if (['null', 'undefined', 'nan'].includes(text.toLowerCase())) continue;
            return text;
        }
        return '';
    }, []);

    const normalizeEntityAssetType = useCallback((value) => {
        const stable = String(value || '').trim().toLowerCase();
        if (!stable) return 'all';
        if (
            ['character', 'characters', 'char', 'role', 'roles', '人物', '角色'].includes(stable)
            || stable.includes('char')
            || stable.includes('role')
            || stable.includes('角色')
            || stable.includes('人物')
        ) return 'character';
        if (
            ['prop', 'props', '道具', '物件'].includes(stable)
            || stable.includes('prop')
            || stable.includes('道具')
            || stable.includes('物件')
        ) return 'prop';
        if (
            ['environment', 'environments', 'scene', 'scenes', 'poster', '背景', '场景', '环境', '封面'].includes(stable)
            || stable.includes('env')
            || stable.includes('scene')
            || stable.includes('poster')
            || stable.includes('背景')
            || stable.includes('场景')
            || stable.includes('环境')
            || stable.includes('封面')
        ) return 'environment';
        return 'all';
    }, []);

    const isImageAssetType = useCallback((value) => {
        const stable = String(value || '').trim().toLowerCase();
        if (!stable) return false;
        return stable === 'image'
            || stable.includes('image')
            || stable.includes('frame')
            || stable.includes('photo');
    }, []);

    const getAssetProjectId = useCallback((asset) => {
        const meta = getAssetMeta(asset);
        const idVal = pickAssetMetaValue(meta, ['project_id', 'projectId', 'owner_project_id', 'ownerProjectId']) || asset?.project_id;
        return String(idVal || '').trim();
    }, [getAssetMeta, pickAssetMetaValue]);

    const getAssetProjectLabel = useCallback((asset) => {
        const meta = getAssetMeta(asset);
        const projectId = String(pickAssetMetaValue(meta, ['project_id', 'projectId', 'owner_project_id', 'ownerProjectId']) || '').trim();
        const projectTitle = String(pickAssetMetaValue(meta, ['project_title', 'projectTitle', 'owner_project_title', 'ownerProjectTitle']) || '').trim();
        if (projectTitle && projectId) return `${projectTitle} (#${projectId})`;
        if (projectTitle) return projectTitle;
        if (projectId) return `Project #${projectId}`;
        return t('未标注项目', 'Unassigned Project');
    }, [getAssetMeta, pickAssetMetaValue, t]);

    const getAssetEntityId = useCallback((asset) => {
        const meta = getAssetMeta(asset);
        return String(
            pickAssetMetaValue(meta, [
                'entity_id',
                'entityId',
                'subject_id',
                'subjectId',
                'character_id',
                'characterId',
                'owner_entity_id',
                'ownerEntityId',
            ]) || asset?.entity_id || asset?.character_id || ''
        ).trim();
    }, [getAssetMeta, pickAssetMetaValue]);

    const resolveLinkedAssetForEntity = useCallback((entity) => {
        if (!entity) return null;
        const imageUrl = String(entity?.image_url || '').trim();
        if (!imageUrl || !(assets?.length)) return null;

        const entityTokens = collectAssetUrlTokens(imageUrl);
        if (!(entityTokens instanceof Set) || entityTokens.size === 0) return null;

        const entityId = String(entity?.id || '').trim();
        let best = null;
        let bestScore = -1;

        for (const asset of assets) {
            const assetTokens = collectAssetUrlTokens(asset?.url);
            let urlMatch = false;
            for (const token of entityTokens) {
                if (assetTokens.has(token)) {
                    urlMatch = true;
                    break;
                }
            }
            if (!urlMatch) continue;

            const assetEntityId = String(getAssetEntityId(asset) || '').trim();
            const score = (entityId && entityId !== 'new' && assetEntityId === entityId) ? 2 : 1;
            if (score > bestScore) {
                bestScore = score;
                best = asset;
            }
        }
        return best;
    }, [assets, collectAssetUrlTokens, getAssetEntityId]);

    useEffect(() => {
        if (!viewingEntity?.image_url) {
            setEntityDetailLinkedAsset(null);
            return;
        }
        if (!assets.length && !assetsLoading) {
            void loadAssets({ includeHistoricalEpisodeAssets: false });
            return;
        }
        setEntityDetailLinkedAsset(resolveLinkedAssetForEntity(viewingEntity));
    }, [viewingEntity?.id, viewingEntity?.image_url, assets, assetsLoading, resolveLinkedAssetForEntity, loadAssets]);

    useEffect(() => {
        if (!viewingEntity?.image_url || entityMetaProbing) return;
        const linked = entityDetailLinkedAsset;
        if (!linked?.id) return;

        const meta = linked?.meta_info && typeof linked.meta_info === 'object' ? linked.meta_info : {};
        const metaMissing = !meta.resolution && !meta.width && !meta.height;
        if (!metaMissing) return;

        let cancelled = false;
        (async () => {
            try {
                setEntityMetaProbing(true);
                const res = await probeAssetMetadata(linked.id);
                if (cancelled) return;
                if (res?.asset) {
                    setEntityDetailLinkedAsset(res.asset);
                    setAssets((prev) => prev.map((item) => (item.id === res.asset.id ? res.asset : item)));
                }
            } catch (e) {
                if (!cancelled) console.error(e);
            } finally {
                if (!cancelled) setEntityMetaProbing(false);
            }
        })();
        return () => { cancelled = true; };
    }, [viewingEntity?.id, viewingEntity?.image_url, entityDetailLinkedAsset?.id]);

    const resolveAssetEntity = useCallback((asset) => {
        const entityId = getAssetEntityId(asset);
        if (!entityId) return null;
        const found = (allEntities || []).find((entity) => String(entity?.id || '').trim() === entityId) || null;
        if (!found || found.is_deleted) return null;
        return found;
    }, [allEntities, getAssetEntityId]);

    const resolveAssetImageUrlEntity = useCallback((asset) => {
        const assetTokens = collectAssetUrlTokens(asset?.url);
        if (!(assetTokens instanceof Set) || assetTokens.size === 0) return null;
        const matches = (allEntities || []).filter((entity) => {
            if (!entity || entity.is_deleted) return false;
            const imageUrl = String(entity?.image_url || '').trim();
            if (!imageUrl) return false;
            const entityTokens = collectAssetUrlTokens(imageUrl);
            for (const token of entityTokens) {
                if (assetTokens.has(token)) return true;
            }
            return false;
        });
        if (!matches.length) return null;
        const assetEntityId = getAssetEntityId(asset);
        return matches.find((entity) => String(entity?.id || '').trim() === assetEntityId) || matches[0];
    }, [allEntities, collectAssetUrlTokens, getAssetEntityId]);

    const getAssetEpisodeId = useCallback((asset) => {
        const entityRecord = resolveAssetEntity(asset) || resolveAssetImageUrlEntity(asset);
        const entityEpisodeId = String(entityRecord?.episode_id || '').trim();
        if (entityEpisodeId) return entityEpisodeId;
        const directEpisodeId = String(asset?.episode_id || '').trim();
        if (directEpisodeId) return directEpisodeId;
        const meta = getAssetMeta(asset);
        const episodeId = pickAssetMetaValue(meta, ['episode_id', 'episodeId', 'owner_episode_id', 'ownerEpisodeId']);
        return String(episodeId || '').trim();
    }, [getAssetMeta, pickAssetMetaValue, resolveAssetEntity, resolveAssetImageUrlEntity]);

    const resolveEpisodeName = useCallback((episode, metaTitle = '') => {
        const info = episode?.episode_info && typeof episode.episode_info === 'object'
            ? episode.episode_info
            : {};
        const nestedGlobal = info?.e_global_info && typeof info.e_global_info === 'object'
            ? info.e_global_info
            : {};
        const candidates = [
            info?.script_title,
            info?.episode_title,
            info?.episode_name,
            info?.title,
            nestedGlobal?.script_title,
            episode?.title,
            metaTitle,
        ];
        for (const candidate of candidates) {
            const raw = String(candidate || '').trim();
            if (!raw) continue;
            const normalized = normalizeEpisodeTitleForDisplay(raw);
            // Prefer a real name (not only "Episode 1" / "第1集").
            if (normalized) return normalized;
        }
        // Fall back to the first non-empty raw title (may be "Episode 1").
        for (const candidate of candidates) {
            const raw = String(candidate || '').trim();
            if (raw) return raw;
        }
        return '';
    }, []);

    const resolveEpisodeNumber = useCallback((episode, epIndex = -1) => episodeSortNumber(episode, epIndex), []);

    /** Always prefer「分集号 + 分集名」, never bare episode id. */
    const resolveEpisodeDisplayLabelById = useCallback((episodeId, metaTitle = '') => {
        const id = String(episodeId || '').trim();
        const episodeList = Array.isArray(episodes) ? episodes : [];
        const epIndex = id
            ? episodeList.findIndex((ep) => String(ep?.id || '').trim() === id)
            : -1;
        const ep = epIndex >= 0 ? episodeList[epIndex] : null;
        const episodeName = resolveEpisodeName(ep, metaTitle);
        const episodeNumber = episodeDisplayNumber(ep, episodeList);

        if (episodeNumber && episodeName) {
            return t(`第${episodeNumber}集 · ${episodeName}`, `Ep ${episodeNumber} · ${episodeName}`);
        }
        if (episodeName) {
            return episodeName;
        }
        if (episodeNumber) {
            return t(`第${episodeNumber}集`, `Episode ${episodeNumber}`);
        }
        if (id) return `${t('分集', 'Episode')} #${id}`;
        return t('未标注分集', 'Unassigned Episode');
    }, [episodes, resolveEpisodeName, t]);

    const getAssetEpisodeLabel = useCallback((asset) => {
        const meta = getAssetMeta(asset);
        const episodeId = getAssetEpisodeId(asset);
        const episodeTitle = String(pickAssetMetaValue(meta, [
            'episode_title', 'episodeTitle', 'owner_episode_title', 'ownerEpisodeTitle',
            'script_title', 'scriptTitle', 'episode_name', 'episodeName',
            'source_asset_episode_title',
        ]) || '').trim();
        return resolveEpisodeDisplayLabelById(episodeId, episodeTitle);
    }, [getAssetEpisodeId, getAssetMeta, pickAssetMetaValue, resolveEpisodeDisplayLabelById]);

    const getEntityEpisodeLabel = useCallback((entity) => {
        const episodeId = String(entity?.episode_id || '').trim();
        return resolveEpisodeDisplayLabelById(episodeId, '');
    }, [resolveEpisodeDisplayLabelById]);

    const getEntityTypeShortLabel = useCallback((entityOrType) => {
        const type = String(
            (typeof entityOrType === 'string' ? entityOrType : entityOrType?.type) || ''
        ).trim().toLowerCase();
        if (type === 'character') return t('角色', 'Char');
        if (type === 'prop') return t('道具', 'Prop');
        if (type === 'environment') return t('环境', 'Env');
        if (type === 'poster') return t('海报', 'Poster');
        return type || t('资产', 'Asset');
    }, [t]);

    /** Caption for auto-matched / dependency reference cards: which episode + which asset. */
    const getDependencySourceInfo = useCallback((depEntity, hostEntity = null, depToken = '') => {
        if (!depEntity) return null;
        const episodeLabel = getEntityEpisodeLabel(depEntity);
        const typeLabel = getEntityTypeShortLabel(depEntity);
        const assetName = String(depEntity.name || depEntity.name_en || '').trim() || `#${depEntity.id}`;
        const hostEp = String(hostEntity?.episode_id || currentEpisode?.id || '').trim();
        const depEp = String(depEntity.episode_id || '').trim();
        const isCrossEpisode = Boolean(hostEp && depEp && hostEp !== depEp);
        const token = String(depToken || '').trim().toLowerCase();
        const isExistingIdDep = /^(?:existing[_ \s]*id|entity[_ \s]*id|id)\s*[:#=]\s*\d+$/i.test(token) || /^\d+$/.test(token);
        const isAutoMatched = isCrossEpisode || isExistingIdDep;
        const summaryLine = `${episodeLabel} · ${typeLabel}`;
        const fullTitle = `${episodeLabel} · ${typeLabel} · ${assetName}`;
        return {
            episodeLabel,
            typeLabel,
            assetName,
            isCrossEpisode,
            isAutoMatched,
            summaryLine,
            fullTitle,
        };
    }, [currentEpisode?.id, getEntityEpisodeLabel, getEntityTypeShortLabel]);

    const renderDependencySourceCaption = useCallback((depEntity, hostEntity = null, depToken = '', { excluded = false } = {}) => {
        const info = getDependencySourceInfo(depEntity, hostEntity, depToken);
        if (!info) return null;
        return (
            <>
                <div
                    className={`text-[9px] truncate px-0.5 leading-tight ${excluded ? 'text-white/30' : 'text-sky-200/90'}`}
                    title={info.fullTitle}
                >
                    {info.summaryLine}
                </div>
                {info.isAutoMatched ? (
                    <div className={`text-[8px] px-0.5 leading-tight ${excluded ? 'text-white/25' : 'text-amber-300/85'}`}>
                        {info.isCrossEpisode
                            ? t('跨集自动匹配', 'Auto · other ep')
                            : t('自动匹配', 'Auto-matched')}
                    </div>
                ) : null}
            </>
        );
    }, [getDependencySourceInfo, t]);

    const normalizeAssetImageType = useCallback((value) => {
        const stable = String(value || '').trim().toLowerCase();
        if (!stable) return '';
        // Asset rows use type/asset_type="image|subject"; those are media kinds, not entity categories.
        if (['image', 'images', 'subject', 'subjects', 'photo', 'frame', 'frames'].includes(stable)) return '';
        if (['character', 'characters', 'char', 'role', 'roles', '人物', '角色'].includes(stable)) return 'character';
        if (['prop', 'props', '道具', '物件'].includes(stable)) return 'prop';
        if (['environment', 'environments', 'scene', 'scenes', 'poster', '背景', '场景', '环境', '封面'].includes(stable)) return 'environment';
        return stable;
    }, []);

    const getAssetEntityDisplayName = useCallback((asset) => {
        const meta = getAssetMeta(asset);
        const entityId = String(
            getAssetEntityId(asset) ||
            ''
        ).trim();

        let entityRecord = null;
        if (entityId) {
            entityRecord = (allEntities || []).find((entity) => String(entity?.id || '').trim() === entityId) || null;
        }
        if (!entityRecord) {
            entityRecord = resolveAssetImageUrlEntity(asset);
        }

        const nameZh = String(
            entityRecord?.name ||
            pickAssetMetaValue(meta, ['entity_name', 'entityName', 'subject_name', 'subjectName', 'character_name', 'characterName', 'owner_entity_name', 'ownerEntityName', 'entity_name_ascii', 'entityNameAscii', 'subject_name_ascii', 'subjectNameAscii', 'character_name_ascii', 'characterNameAscii']) ||
            ''
        ).trim();
        const nameEn = String(
            entityRecord?.name_en ||
            pickAssetMetaValue(meta, ['entity_name_en', 'entityNameEn', 'subject_name_en', 'subjectNameEn', 'character_name_en', 'characterNameEn', 'owner_entity_name_en', 'ownerEntityNameEn', 'entity_name_ascii', 'entityNameAscii', 'subject_name_ascii', 'subjectNameAscii', 'character_name_ascii', 'characterNameAscii']) ||
            ''
        ).trim();

        const isSubset = nameZh && nameEn && (nameZh.toLowerCase().includes(nameEn.toLowerCase()) || nameEn.toLowerCase().includes(nameZh.toLowerCase()));
        if (nameZh && nameEn && !isSubset) return `${nameZh} / ${nameEn}`;
        if (nameZh) return nameZh;
        if (nameEn) return nameEn;
        return '';
    }, [allEntities, getAssetEntityId, getAssetMeta, pickAssetMetaValue, resolveAssetImageUrlEntity]);

    const normalizeEntityLookupKey = useCallback((value) => {
        return String(value || '').trim().toLowerCase().replace(/[^a-z0-9\u4e00-\u9fa5]+/gi, '');
    }, []);

    const collectAssetEntityNameKeys = useCallback((asset) => {
        const meta = getAssetMeta(asset);
        const entityId = String(getAssetEntityId(asset) || '').trim();
        let entityRecord = entityId
            ? (allEntities || []).find((entity) => String(entity?.id || '').trim() === entityId) || null
            : null;
        if (!entityRecord) {
            entityRecord = resolveAssetImageUrlEntity(asset);
        }

        const rawNames = [
            entityRecord?.name,
            entityRecord?.name_en,
            pickAssetMetaValue(meta, ['entity_name', 'entityName', 'subject_name', 'subjectName', 'character_name', 'characterName', 'owner_entity_name', 'ownerEntityName']),
            pickAssetMetaValue(meta, ['entity_name_en', 'entityNameEn', 'subject_name_en', 'subjectNameEn', 'character_name_en', 'characterNameEn', 'owner_entity_name_en', 'ownerEntityNameEn']),
            pickAssetMetaValue(meta, ['entity_name_ascii', 'entityNameAscii', 'subject_name_ascii', 'subjectNameAscii', 'character_name_ascii', 'characterNameAscii']),
            asset?.name,
            asset?.filename,
            asset?.remark,
        ];

        const displayName = getAssetEntityDisplayName(asset);
        if (displayName) {
            rawNames.push(displayName);
            String(displayName).split(/\s*\/\s*/).forEach((part) => rawNames.push(part));
        }

        const fileLabel = String(asset?.filename || asset?.name || '').trim().replace(/\.[a-z0-9]{2,5}$/i, '');
        if (fileLabel) rawNames.push(fileLabel);

        const keys = new Set();
        rawNames.forEach((value) => {
            const key = normalizeEntityLookupKey(value);
            if (key) keys.add(key);
        });
        return keys;
    }, [allEntities, getAssetEntityDisplayName, getAssetEntityId, getAssetMeta, normalizeEntityLookupKey, pickAssetMetaValue, resolveAssetImageUrlEntity]);

    const resolveAssetEntityByName = useCallback((asset) => {
        const nameKeys = collectAssetEntityNameKeys(asset);
        if (!nameKeys.size) return null;
        const meta = getAssetMeta(asset);
        const preferredType = normalizeAssetImageType(
            pickAssetMetaValue(meta, ['entity_type', 'entityType', 'subject_type', 'subjectType', 'category']) || ''
        );
        return (allEntities || []).find((entity) => {
            const entityType = normalizeAssetImageType(entity?.type || entity?.entity_type || entity?.subject_type || '');
            if (preferredType && entityType && preferredType !== entityType) return false;
            const entityKeys = [entity?.name, entity?.name_en].map(normalizeEntityLookupKey).filter(Boolean);
            return entityKeys.some((key) => nameKeys.has(key));
        }) || null;
    }, [allEntities, collectAssetEntityNameKeys, getAssetMeta, normalizeAssetImageType, normalizeEntityLookupKey, pickAssetMetaValue]);

    const isExplicitShotAsset = useCallback((asset) => {
        const meta = getAssetMeta(asset);
        const frameType = String(
            pickAssetMetaValue(meta, ['asset_type', 'assetType', 'frame_type', 'frameType']) || ''
        ).trim().toLowerCase();
        if (
            frameType.includes('start')
            || frameType.includes('end')
            || frameType.includes('keyframe')
            || frameType.includes('video')
            || frameType.includes('shot')
        ) return true;

        const shotNumber = String(pickAssetMetaValue(meta, ['shot_number', 'shotNumber', 'shot_no', 'shotNo']) || '').trim();
        const shotName = String(pickAssetMetaValue(meta, ['shot_name', 'shotName']) || '').trim();
        if (shotNumber || shotName) return true;

        const assetName = String(asset?.name || asset?.filename || asset?.remark || '').trim().toLowerCase();
        return assetName.includes('分镜') || assetName.includes('storyboard') || assetName.includes('shot_');
    }, [getAssetMeta, pickAssetMetaValue]);

    const getAssetDisplayName = useCallback((asset) => {
        const entityDisplay = getAssetEntityDisplayName(asset);
        if (entityDisplay) return entityDisplay;

        const stableName = String(asset?.name || '').trim();
        if (stableName) return stableName;
        const fileName = String(asset?.filename || '').trim();
        if (fileName) return fileName;
        const remark = String(asset?.remark || '').trim();
        if (remark) return remark;
        return String(asset?.id || '').trim() || t('未命名素材', 'Unnamed asset');
    }, [getAssetEntityDisplayName, t]);

    const getAssetImageType = useCallback((asset) => {
        const meta = getAssetMeta(asset);
        const source = String(pickAssetMetaValue(meta, ['source']) || '').trim().toLowerCase();

        const stableType = String(
            asset?.type
            || pickAssetMetaValue(meta, ['asset_type', 'assetType', 'frame_type', 'frameType', 'content_type', 'contentType'])
            || meta?.mime_type
            || meta?.content_type
            || ''
        ).trim().toLowerCase();
        const url = String(asset?.url || '').trim().toLowerCase();
        if (
            stableType === 'video'
            || stableType.startsWith('video/')
            || String(meta?.asset_type || meta?.frame_type || '').trim().toLowerCase().includes('video')
            || String(meta?.mime_type || meta?.content_type || '').trim().toLowerCase().startsWith('video/')
            || /\.(mp4|mov|mkv|webm|avi|m4v)(\?.*)?$/i.test(url)
        ) {
            return 'video';
        }

        if (isExplicitShotAsset(asset)) return '';

        const entityRecord = resolveAssetEntity(asset) || resolveAssetImageUrlEntity(asset) || resolveAssetEntityByName(asset);
        const entityTypeFromTable = normalizeAssetImageType(
            entityRecord?.type
            || entityRecord?.entity_type
            || entityRecord?.subject_type
            || ''
        );
        if (entityTypeFromTable) return entityTypeFromTable;

        // Prefer subject/entity category fields; asset_type/frame_type are often "subject"/"image".
        const directType = normalizeAssetImageType(String(
            pickAssetMetaValue(meta, [
                'subject_type',
                'subjectType',
                'entity_type',
                'entityType',
                'category',
                'asset_type',
                'assetType',
                'frame_type',
                'frameType',
            ]) ||
            ''
        ));
        if (directType) return directType;

        const entityId = String(
            getAssetEntityId(asset) ||
            asset?.entity_id ||
            ''
        ).trim();
        if (entityId) {
            const fallbackEntityRecord = (allEntities || []).find((entity) => String(entity?.id || '').trim() === entityId) || null;
            const fallbackEntityType = normalizeAssetImageType(fallbackEntityRecord?.type || '');
            if (fallbackEntityType) return fallbackEntityType;
        }

        if (source === 'file_upload') return 'uploaded_asset';
        return '';
    }, [allEntities, getAssetEntityId, getAssetMeta, isExplicitShotAsset, normalizeAssetImageType, pickAssetMetaValue, resolveAssetEntity, resolveAssetEntityByName, resolveAssetImageUrlEntity]);

    const isSelfEntityAsset = useCallback((asset) => {
        const selfEntityId = String(activeAssetLibraryEntity?.id || viewingEntity?.id || selectedEntity?.id || '').trim();
        if (!selfEntityId || selfEntityId === 'new') return false;
        const assetEntityId = String(getAssetEntityId(asset) || asset?.entity_id || '').trim();
        return Boolean(assetEntityId && assetEntityId === selfEntityId);
    }, [activeAssetLibraryEntity?.id, getAssetEntityId, selectedEntity?.id, viewingEntity?.id]);

    const buildRefImageFromLibraryAsset = useCallback((asset) => {
        if (!asset) return null;
        if (isSelfEntityAsset(asset)) {
            showSubjectNotification(t('不能选择当前主体自身作为参考图。', 'Cannot select the current subject itself as a reference image.'), 'warning');
            return null;
        }
        const entityId = getAssetEntityId(asset);
        const linkedEntity = (allEntities || []).find((entity) => String(entity?.id || '').trim() === String(entityId || '').trim()) || null;
        const imageType = getAssetImageType(asset);
        return {
            ...asset,
            name: getAssetDisplayName(asset),
            entity_id: entityId || asset?.entity_id,
            episode_id: getAssetEpisodeId(asset) || linkedEntity?.episode_id,
            episode_label: getAssetEpisodeLabel(asset),
            entity_type: linkedEntity?.type || imageType,
            type_label: getEntityTypeShortLabel(linkedEntity?.type || imageType),
        };
    }, [allEntities, getAssetDisplayName, getAssetEntityId, getAssetEpisodeId, getAssetEpisodeLabel, getAssetImageType, getEntityTypeShortLabel, isSelfEntityAsset, showSubjectNotification, t]);

    const getAssetImageTypeLabel = useCallback((typeName) => {
        const normalized = String(typeName || '').trim().toLowerCase();
        if (normalized === 'character') return t('角色素材', 'Character Assets');
        if (normalized === 'prop') return t('道具素材', 'Prop Assets');
        if (normalized === 'environment') return t('环境素材', 'Environment Assets');
        if (normalized === 'video') return t('视频素材', 'Video Assets');
        if (normalized === 'uploaded_asset') {
            return t('上传资产', 'Uploaded Asset');
        }
        return typeName;
    }, [t]);

    const selectedEntityAliasIds = useMemo(() => {
        const selectedId = String(activeAssetLibraryEntity?.id || '').trim();
        const selectedType = normalizeAssetImageType(activeAssetLibraryEntity?.type || activeAssetLibraryEntity?.entity_type || activeAssetLibraryEntity?.subject_type || '');
        const selectedAttrs = getEntityCustomAttributes(activeAssetLibraryEntity);
        const selectedClonedFromId = String(selectedAttrs?.cloned_from_entity_id || '').trim();
        const nameKeys = new Set(
            [activeAssetLibraryEntity?.name, activeAssetLibraryEntity?.name_en]
                .map(normalizeEntityLookupKey)
                .filter(Boolean)
        );
        const ids = new Set();
        if (selectedId) ids.add(selectedId);
        if (selectedClonedFromId) ids.add(selectedClonedFromId);
        (allEntities || []).forEach((entity) => {
            if (entity?.is_deleted) return;
            const entityId = String(entity?.id || '').trim();
            if (!entityId) return;
            const entityType = normalizeAssetImageType(entity?.type || entity?.entity_type || entity?.subject_type || '');
            if (selectedType && entityType && entityType !== selectedType) return;
            const entityAttrs = getEntityCustomAttributes(entity);
            const entityClonedFromId = String(entityAttrs?.cloned_from_entity_id || '').trim();
            const entityNameKeys = [entity?.name, entity?.name_en].map(normalizeEntityLookupKey).filter(Boolean);
            if (
                entityNameKeys.some((key) => nameKeys.has(key))
                || (selectedId && entityClonedFromId === selectedId)
                || (selectedClonedFromId && entityId === selectedClonedFromId)
                || (selectedClonedFromId && entityClonedFromId === selectedClonedFromId)
            ) {
                ids.add(entityId);
                if (entityClonedFromId) ids.add(entityClonedFromId);
            }
        });
        return ids;
    }, [activeAssetLibraryEntity, allEntities, getEntityCustomAttributes, normalizeAssetImageType, normalizeEntityLookupKey]);

    const selectedEntityAliasImageTokens = useMemo(() => {
        const tokenSet = new Set();
        const pushEntityTokens = (entity) => {
            const imageUrl = String(entity?.image_url || '').trim();
            if (!imageUrl) return;
            collectAssetUrlTokens(imageUrl).forEach((token) => tokenSet.add(token));
        };
        pushEntityTokens(activeAssetLibraryEntity);
        (allEntities || []).forEach((entity) => {
            const entityId = String(entity?.id || '').trim();
            if (!entityId || !selectedEntityAliasIds.has(entityId)) return;
            pushEntityTokens(entity);
        });
        return tokenSet;
    }, [activeAssetLibraryEntity, allEntities, collectAssetUrlTokens, selectedEntityAliasIds]);

    const doesAssetMatchSelectedEntityImageUrl = useCallback((asset) => {
        if (!(selectedEntityAliasImageTokens instanceof Set) || selectedEntityAliasImageTokens.size === 0) return false;
        const assetTokens = collectAssetUrlTokens(asset?.url);
        for (const token of assetTokens) {
            if (selectedEntityAliasImageTokens.has(token)) return true;
        }
        return false;
    }, [collectAssetUrlTokens, selectedEntityAliasImageTokens]);

    const doesAssetMatchSelectedEntity = useCallback((asset) => {
        const selectedId = String(activeAssetLibraryEntity?.id || '').trim();
        if (!selectedId) return true;

        const selectedType = normalizeAssetImageType(activeAssetLibraryEntity?.type || activeAssetLibraryEntity?.entity_type || activeAssetLibraryEntity?.subject_type || '');
        const assetType = getAssetImageType(asset);
        if (
            selectedType
            && assetType
            && assetType !== selectedType
            && assetType !== 'uploaded_asset'
        ) return false;

        const assetEntityId = String(getAssetEntityId(asset) || '').trim();
        if (assetEntityId && selectedEntityAliasIds.has(assetEntityId)) return true;
        if (doesAssetMatchSelectedEntityImageUrl(asset)) return true;

        const selectedNameKeys = [activeAssetLibraryEntity?.name, activeAssetLibraryEntity?.name_en]
            .map(normalizeEntityLookupKey)
            .filter(Boolean);
        if (!selectedNameKeys.length) return false;

        const assetNameKeys = collectAssetEntityNameKeys(asset);
        if (selectedNameKeys.some((key) => assetNameKeys.has(key))) return true;

        // Filename / remark often embeds the entity name (e.g. 宁瑶_xxx.png).
        for (const selectedKey of selectedNameKeys) {
            if (selectedKey.length < 2) continue;
            for (const assetKey of assetNameKeys) {
                if (assetKey.includes(selectedKey) || selectedKey.includes(assetKey)) return true;
            }
        }
        return false;
    }, [activeAssetLibraryEntity, collectAssetEntityNameKeys, doesAssetMatchSelectedEntityImageUrl, getAssetEntityId, getAssetImageType, normalizeAssetImageType, normalizeEntityLookupKey, selectedEntityAliasIds]);

    const preferredAssetImageType = useMemo(() => {
        return inferPreferredAssetImageType(activeAssetLibraryEntity);
    }, [activeAssetLibraryEntity, allEntities, subTab]);

    const assetScopedImageTypeOptions = useMemo(() => {
        const options = [
            { value: 'all', label: t('全部素材（兜底）', 'All Materials (Fallback)') },
        ];
        if (preferredAssetImageType && preferredAssetImageType !== 'all') {
            options.unshift({
                value: preferredAssetImageType,
                label: getAssetImageTypeLabel(preferredAssetImageType),
            });
        }
        const hasVideoAssets = Array.isArray(assets) && assets.some((asset) => getAssetImageType(asset) === 'video');
        if (hasVideoAssets && !options.some((item) => item.value === 'video')) {
            options.push({ value: 'video', label: getAssetImageTypeLabel('video') });
        }
        return options;
    }, [assets, getAssetImageType, getAssetImageTypeLabel, preferredAssetImageType, t]);

    const assetPickerDiagRef = useRef('');
    const assetLibraryContextResetRef = useRef('');

    const assetProjectOptions = useMemo(() => {
        const map = new Map();
        for (const asset of assets || []) {
            const projectId = getAssetProjectId(asset);
            if (!projectId) continue;
            if (!map.has(projectId)) {
                map.set(projectId, getAssetProjectLabel(asset));
            }
        }
        return Array.from(map.entries())
            .map(([value, label]) => ({ value, label }))
            .sort((a, b) => a.label.localeCompare(b.label));
    }, [assets, getAssetProjectId, getAssetProjectLabel]);

    const currentBoundPickerRows = useMemo(() => buildCurrentBoundPickerRows({
        entities: allEntities,
        assets,
        episodes,
        excludeEntityId: String(activeAssetLibraryEntity?.id || '').trim(),
        isEphemeral: isEphemeralProviderMediaUrl,
        collectTokens: collectAssetUrlTokens,
    }), [activeAssetLibraryEntity?.id, allEntities, assets, collectAssetUrlTokens, episodes]);

    const assetEpisodeOptions = useMemo(() => {
        const map = new Map();
        for (const asset of currentBoundPickerRows) {
            const episodeId = getAssetEpisodeId(asset);
            if (!episodeId || map.has(episodeId)) continue;
            map.set(episodeId, {
                label: getAssetEpisodeLabel(asset),
                number: Number(asset?.bound_episode_number) || 0,
            });
        }
        return Array.from(map.entries())
            .map(([value, item]) => ({ value: `ep:${value}`, label: item.label, number: item.number }))
            .sort((a, b) => {
                if (a.number !== b.number) return a.number - b.number;
                return String(a.label || '').localeCompare(String(b.label || ''));
            });
    }, [currentBoundPickerRows, getAssetEpisodeId, getAssetEpisodeLabel]);

    const libraryFilteredAssets = useMemo(() => {
        const sourceAssets = currentBoundPickerRows;
        // Soft-deleted rows should never appear in reuse pickers (defense in depth).
        const activeAssets = sourceAssets.filter((asset) => !asset?.is_deleted);
        // Manual dependency / reuse picker: never offer the current entity's own record.
        const nonSelfAssets = activeAssets.filter((asset) => !isSelfEntityAsset(asset));
        const nonShotAssets = nonSelfAssets.filter((asset) => !isExplicitShotAsset(asset));
        const selectedNameKeys = [activeAssetLibraryEntity?.name, activeAssetLibraryEntity?.name_en]
            .map(normalizeEntityLookupKey)
            .filter(Boolean);
        const characterCandidates = nonShotAssets
            .filter((asset) => {
                const imageType = getAssetImageType(asset);
                if (imageType === 'character') return true;
                return imageType === 'uploaded_asset' && preferredAssetImageType === 'character' && doesAssetMatchSelectedEntityImageUrl(asset);
            })
            .slice(0, 12)
            .map((asset) => {
                const meta = getAssetMeta(asset);
                return {
                    id: asset?.id,
                    name: asset?.name || asset?.filename || asset?.remark || '',
                    entityId: getAssetEntityId(asset),
                    episodeId: getAssetEpisodeId(asset),
                    imageType: getAssetImageType(asset),
                    entityName: pickAssetMetaValue(meta, ['entity_name', 'entityName', 'subject_name', 'subjectName', 'character_name', 'characterName', 'owner_entity_name', 'ownerEntityName']) || '',
                    entityNameEn: pickAssetMetaValue(meta, ['entity_name_en', 'entityNameEn', 'subject_name_en', 'subjectNameEn', 'character_name_en', 'characterNameEn', 'owner_entity_name_en', 'ownerEntityNameEn']) || '',
                    matchesById: selectedEntityAliasIds.has(String(getAssetEntityId(asset) || '').trim()),
                    matchesByImageUrl: doesAssetMatchSelectedEntityImageUrl(asset),
                    matchesByName: (() => {
                        const nameKeys = new Set([
                            pickAssetMetaValue(meta, ['entity_name', 'entityName', 'subject_name', 'subjectName', 'character_name', 'characterName']),
                            pickAssetMetaValue(meta, ['entity_name_en', 'entityNameEn', 'subject_name_en', 'subjectNameEn', 'character_name_en', 'characterNameEn']),
                            getAssetEntityDisplayName(asset),
                        ].map(normalizeEntityLookupKey).filter(Boolean));
                        return selectedNameKeys.some((key) => nameKeys.has(key));
                    })(),
                };
            });

        // 「全部素材（兜底）」: skip name/entity matching — any non-deleted image can be
        // manually associated onto the current subject. Preferred type filters keep name scoping.
        const isFallbackAllMaterials = assetImageTypeFilter === 'all';
        const hasSelectedEntity = Boolean(String(activeAssetLibraryEntity?.id || '').trim());
        const entityMatchedAssets = (isFallbackAllMaterials || !hasSelectedEntity)
            ? nonShotAssets.filter((asset) => getAssetImageType(asset) !== 'video')
            : nonShotAssets.filter((asset) => doesAssetMatchSelectedEntity(asset));
        const episodeMatchedAssets = entityMatchedAssets.filter((asset) => {
            if (assetEpisodeFilter === 'all') return true;
            const episodeId = getAssetEpisodeId(asset);
            const wantedEpisodeId = String(assetEpisodeFilter || '').replace(/^ep:/, '').trim();
            if (episodeId === wantedEpisodeId) return true;
            // Keep subject assets that match the current entity but lack episode meta.
            if (!isFallbackAllMaterials && !episodeId && doesAssetMatchSelectedEntity(asset)) return true;
            if (isFallbackAllMaterials) return false;
            const namedEntity = resolveAssetEntityByName(asset);
            return Boolean(namedEntity && String(namedEntity?.episode_id || '').trim() === wantedEpisodeId);
        });
        const typeMatchedAssets = episodeMatchedAssets.filter((asset) => {
            const imageType = getAssetImageType(asset);
            if (isFallbackAllMaterials) return true;
            if (!imageType && doesAssetMatchSelectedEntity(asset)) return true;
            if (imageType === 'uploaded_asset' && assetImageTypeFilter === preferredAssetImageType && (
                doesAssetMatchSelectedEntityImageUrl(asset) || doesAssetMatchSelectedEntity(asset)
            )) {
                return true;
            }
            return imageType === assetImageTypeFilter;
        });

        if (typeof window !== 'undefined') {
            console.log('[设计资产][library-filter-stages]', {
                entity: {
                    id: String(activeAssetLibraryEntity?.id || ''),
                    name: activeAssetLibraryEntity?.name || activeAssetLibraryEntity?.name_en || '',
                    type: String(activeAssetLibraryEntity?.type || activeAssetLibraryEntity?.entity_type || activeAssetLibraryEntity?.subject_type || ''),
                    aliasIds: Array.from(selectedEntityAliasIds),
                    aliasImageTokens: Array.from(selectedEntityAliasImageTokens),
                    selectedNameKeys,
                },
                filters: {
                    assetEpisodeFilter,
                    assetImageTypeFilter,
                },
                counts: {
                    source: sourceAssets.length,
                    active: activeAssets.length,
                    nonSelf: nonSelfAssets.length,
                    nonShot: nonShotAssets.length,
                    entityMatched: entityMatchedAssets.length,
                    episodeMatched: episodeMatchedAssets.length,
                    typeMatched: typeMatchedAssets.length,
                },
                characterCandidates,
                sampleAfterEntity: entityMatchedAssets.slice(0, 8).map((asset) => ({
                    id: asset?.id,
                    name: asset?.name || asset?.filename || asset?.remark || '',
                    entityId: getAssetEntityId(asset),
                    episodeId: getAssetEpisodeId(asset),
                    imageType: getAssetImageType(asset),
                })),
            });
            console.log(
                '[设计资产][library-filter-stages:flat]',
                JSON.stringify({
                    entity: {
                        id: String(activeAssetLibraryEntity?.id || ''),
                        name: activeAssetLibraryEntity?.name || activeAssetLibraryEntity?.name_en || '',
                        type: String(activeAssetLibraryEntity?.type || activeAssetLibraryEntity?.entity_type || activeAssetLibraryEntity?.subject_type || ''),
                        aliasIds: Array.from(selectedEntityAliasIds),
                        aliasImageTokens: Array.from(selectedEntityAliasImageTokens),
                        selectedNameKeys,
                    },
                    filters: {
                        assetEpisodeFilter,
                        assetImageTypeFilter,
                    },
                    counts: {
                        source: sourceAssets.length,
                        active: activeAssets.length,
                        nonSelf: nonSelfAssets.length,
                        nonShot: nonShotAssets.length,
                        entityMatched: entityMatchedAssets.length,
                        episodeMatched: episodeMatchedAssets.length,
                        typeMatched: typeMatchedAssets.length,
                    },
                    characterCandidates,
                    sampleAfterEntity: entityMatchedAssets.slice(0, 8).map((asset) => ({
                        id: asset?.id,
                        name: asset?.name || asset?.filename || asset?.remark || '',
                        entityId: getAssetEntityId(asset),
                        episodeId: getAssetEpisodeId(asset),
                        imageType: getAssetImageType(asset),
                    })),
                })
            );
        }

        return typeMatchedAssets;
    }, [activeAssetLibraryEntity, assetEpisodeFilter, assetImageTypeFilter, currentBoundPickerRows, doesAssetMatchSelectedEntity, doesAssetMatchSelectedEntityImageUrl, getAssetEntityDisplayName, getAssetEntityId, getAssetEpisodeId, getAssetImageType, getAssetMeta, isExplicitShotAsset, isSelfEntityAsset, normalizeEntityLookupKey, pickAssetMetaValue, preferredAssetImageType, resolveAssetEntityByName, selectedEntityAliasIds, selectedEntityAliasImageTokens]);

    const assetNameOptions = useMemo(() => {
        return libraryFilteredAssets
            .map((asset) => {
                const name = getAssetDisplayName(asset);
                const episodeNumber = Number(asset?.bound_episode_number);
                const episodeSuffix = Number.isFinite(episodeNumber) && episodeNumber > 0
                    ? t(`第${episodeNumber}集`, `Ep ${episodeNumber}`)
                    : '';
                return {
                    value: String(asset?.id || '').trim(),
                    label: episodeSuffix ? `${name} · ${episodeSuffix}` : name,
                    episodeNumber: Number.isFinite(episodeNumber) && episodeNumber > 0 ? episodeNumber : 0,
                };
            })
            .filter((item) => item.value)
            .sort((a, b) => {
                if (a.episodeNumber !== b.episodeNumber) return a.episodeNumber - b.episodeNumber;
                return String(a.label || '').localeCompare(String(b.label || ''));
            });
    }, [getAssetDisplayName, libraryFilteredAssets, t]);

    const selectedLibraryAsset = useMemo(() => {
        if (!assetNameFilter) return libraryFilteredAssets[0] || null;
        return libraryFilteredAssets.find((asset) => String(asset?.id || '').trim() === assetNameFilter) || null;
    }, [libraryFilteredAssets, assetNameFilter]);

    useEffect(() => {
        if ((!showImageModal || imageModalTab !== 'library') && refSelectionMode !== 'assets') return;
        if (!onLog) return;
        const optionValues = assetScopedImageTypeOptions.map((item) => item.value).join('|');
        const diagSignature = [
            String(activeAssetLibraryEntity?.id || ''),
            String(activeAssetLibraryEntity?.type || activeAssetLibraryEntity?.entity_type || activeAssetLibraryEntity?.subject_type || ''),
            String(assetEpisodeFilter || ''),
            String(assetImageTypeFilter || ''),
            String(assets.length || 0),
            String(libraryFilteredAssets.length || 0),
            optionValues,
        ].join('::');
        if (assetPickerDiagRef.current === diagSignature) return;
        assetPickerDiagRef.current = diagSignature;
        onLog(
            `Asset picker diag: entity=${activeAssetLibraryEntity?.name || activeAssetLibraryEntity?.name_en || activeAssetLibraryEntity?.id || 'N/A'}, raw_type=${String(activeAssetLibraryEntity?.type || activeAssetLibraryEntity?.entity_type || activeAssetLibraryEntity?.subject_type || '').trim() || 'N/A'}, preferred_type=${preferredAssetImageType}, options=${optionValues || 'none'}, episode_filter=${assetEpisodeFilter}, type_filter=${assetImageTypeFilter}, assets_total=${assets.length}, assets_matched=${libraryFilteredAssets.length}`,
            'process'
        );
    }, [activeAssetLibraryEntity, assetEpisodeFilter, assetImageTypeFilter, assetScopedImageTypeOptions, assets.length, imageModalTab, libraryFilteredAssets.length, onLog, preferredAssetImageType, refSelectionMode, showImageModal]);

    const filteredAssets = useMemo(() => {
        const keyword = String(assetKeyword || '').trim().toLowerCase();
        return (assets || []).filter((asset) => {
            if (asset?.is_deleted) return false;
            if (isSelfEntityAsset(asset)) return false;
            const projectId = getAssetProjectId(asset);
            if (assetProjectFilter !== 'all' && projectId !== assetProjectFilter) return false;

            const imageType = getAssetImageType(asset);
            if (assetImageTypeFilter !== 'all' && imageType !== assetImageTypeFilter) return false;

            if (!keyword) return true;
            const meta = getAssetMeta(asset);
            const haystack = [
                asset?.name,
                asset?.filename,
                asset?.remark,
                asset?.url,
                getAssetEntityDisplayName(asset),
                meta?.project_title,
                meta?.project_id,
                meta?.entity_name,
                meta?.entity_name_en,
                meta?.subject_name,
                meta?.subject_name_en,
                meta?.asset_type,
                meta?.frame_type,
                meta?.subject_type,
                meta?.entity_type,
                meta?.category,
            ]
                .map(v => String(v || '').toLowerCase())
                .join(' ');
            return haystack.includes(keyword);
        });
    }, [
        assets,
        assetKeyword,
        assetProjectFilter,
        assetImageTypeFilter,
        getAssetProjectId,
        getAssetImageType,
        getAssetEntityDisplayName,
        getAssetMeta,
        isSelfEntityAsset,
    ]);

    const canAddVisualDependencyToken = useCallback((rawToken, hostEntity = null) => {
        const token = String(rawToken || '').trim();
        if (!token) return { ok: false, reason: 'empty' };
        const host = hostEntity || viewingEntity || selectedEntity || activeAssetLibraryEntity;
        const hostId = String(host?.id || '').trim();
        if (!hostId || hostId === 'new') return { ok: true };

        const resolved = resolveDependencyEntity(token, allEntities, host?.episode_id || currentEpisode?.id, dependencyEpisodeNumberOf(episodes));
        if (resolved && String(resolved.id || '').trim() === hostId) {
            return { ok: false, reason: 'self' };
        }

        const hostNameKeys = new Set(
            [host?.name, host?.name_en]
                .map((item) => normalizeEntityToken(item))
                .filter(Boolean)
        );
        const tokenKey = normalizeEntityToken(token);
        if (tokenKey && hostNameKeys.has(tokenKey)) {
            // Same name alone is ok only if it resolves to a different-episode entity.
            if (!resolved || String(resolved.id || '').trim() === hostId) {
                return { ok: false, reason: 'self' };
            }
        }
        return { ok: true };
    }, [activeAssetLibraryEntity, allEntities, currentEpisode?.id, episodes, selectedEntity, viewingEntity]);

    useEffect(() => {
        const pickerOpen = (showImageModal && imageModalTab === 'library') || refSelectionMode === 'assets';
        if (!pickerOpen) return;
        if (!assetNameOptions.length) {
            if (assetNameFilter) setAssetNameFilter('');
            return;
        }
        if (assetNameFilter && assetNameOptions.some((item) => item.value === assetNameFilter)) return;

        const selectedNameKeys = [activeAssetLibraryEntity?.name, activeAssetLibraryEntity?.name_en]
            .map(normalizeEntityLookupKey)
            .filter(Boolean);
        const preferredByName = assetNameOptions.find((item) => {
            const labelKey = normalizeEntityLookupKey(item.label);
            if (!labelKey || !selectedNameKeys.length) return false;
            return selectedNameKeys.some((key) => (
                labelKey === key
                || (key.length >= 2 && labelKey.includes(key))
                || (labelKey.length >= 2 && key.includes(labelKey))
            ));
        });
        setAssetNameFilter((preferredByName || assetNameOptions[0]).value);
    }, [showImageModal, imageModalTab, refSelectionMode, assetNameOptions, assetNameFilter, activeAssetLibraryEntity, normalizeEntityLookupKey]);

    const imageLibraryViewportRef = useRef(null);
    const imageRefPickerViewportRef = useRef(null);
    const [imageLibraryViewportSize, setImageLibraryViewportSize] = useState({ width: 0, height: 0 });
    const [imageRefPickerViewportSize, setImageRefPickerViewportSize] = useState({ width: 0, height: 0 });
    const [imageLibraryScrollTop, setImageLibraryScrollTop] = useState(0);
    const [imageRefPickerScrollTop, setImageRefPickerScrollTop] = useState(0);

    const resolveAssetGridColumns = useCallback((width) => {
        if (width >= 1024) return 4;
        if (width >= 640) return 3;
        return 2;
    }, []);

    const imageLibraryColumns = useMemo(() => resolveAssetGridColumns(imageLibraryViewportSize.width), [resolveAssetGridColumns, imageLibraryViewportSize.width]);
    const imageRefPickerColumns = useMemo(() => resolveAssetGridColumns(imageRefPickerViewportSize.width), [resolveAssetGridColumns, imageRefPickerViewportSize.width]);
    const imageLibraryGap = 16;
    const imageRefPickerGap = 8;

    const imageLibraryRowHeight = useMemo(() => {
        const width = Number(imageLibraryViewportSize.width || 0);
        if (!width) return 220;
        const cardWidth = Math.max(80, (width - imageLibraryGap * (imageLibraryColumns - 1)) / imageLibraryColumns);
        return cardWidth + imageLibraryGap;
    }, [imageLibraryViewportSize.width, imageLibraryColumns]);

    const imageRefPickerRowHeight = useMemo(() => {
        const width = Number(imageRefPickerViewportSize.width || 0);
        if (!width) return 160;
        const cardWidth = Math.max(72, (width - imageRefPickerGap * (imageRefPickerColumns - 1)) / imageRefPickerColumns);
        return cardWidth + imageRefPickerGap;
    }, [imageRefPickerViewportSize.width, imageRefPickerColumns]);

    const buildVirtualWindow = useCallback((itemsLength, columns, rowHeight, viewportHeight, scrollTop, overscanRows = 3) => {
        const totalRows = Math.ceil(Math.max(0, itemsLength) / Math.max(1, columns));
        const visibleRows = Math.max(1, Math.ceil(Math.max(1, viewportHeight) / Math.max(1, rowHeight)));
        const startRow = Math.max(0, Math.floor(Math.max(0, scrollTop) / Math.max(1, rowHeight)) - overscanRows);
        const endRow = Math.min(totalRows, startRow + visibleRows + overscanRows * 2);
        const startIndex = startRow * columns;
        const endIndex = Math.min(itemsLength, endRow * columns);
        return {
            startIndex,
            endIndex,
            topSpacerHeight: startRow * rowHeight,
            bottomSpacerHeight: Math.max(0, totalRows - endRow) * rowHeight,
        };
    }, []);

    const imageLibraryWindow = useMemo(() => buildVirtualWindow(
        filteredAssets.length,
        imageLibraryColumns,
        imageLibraryRowHeight,
        imageLibraryViewportSize.height,
        imageLibraryScrollTop,
        3,
    ), [
        filteredAssets.length,
        imageLibraryColumns,
        imageLibraryRowHeight,
        imageLibraryViewportSize.height,
        imageLibraryScrollTop,
        buildVirtualWindow,
    ]);

    const imageRefPickerWindow = useMemo(() => buildVirtualWindow(
        filteredAssets.length,
        imageRefPickerColumns,
        imageRefPickerRowHeight,
        imageRefPickerViewportSize.height,
        imageRefPickerScrollTop,
        2,
    ), [
        filteredAssets.length,
        imageRefPickerColumns,
        imageRefPickerRowHeight,
        imageRefPickerViewportSize.height,
        imageRefPickerScrollTop,
        buildVirtualWindow,
    ]);

    const imageLibraryVisibleAssets = useMemo(() => {
        const { startIndex, endIndex } = imageLibraryWindow;
        return filteredAssets.slice(startIndex, endIndex);
    }, [filteredAssets, imageLibraryWindow]);

    const imageRefPickerVisibleAssets = useMemo(() => {
        const { startIndex, endIndex } = imageRefPickerWindow;
        return filteredAssets.slice(startIndex, endIndex);
    }, [filteredAssets, imageRefPickerWindow]);

    useEffect(() => {
        if (!showImageModal || imageModalTab !== 'library') return;
        const node = imageLibraryViewportRef.current;
        if (!node) return;

        const updateViewport = () => {
            setImageLibraryViewportSize({
                width: node.clientWidth || 0,
                height: node.clientHeight || 0,
            });
        };

        updateViewport();
        let observer;
        if (typeof ResizeObserver !== 'undefined') {
            observer = new ResizeObserver(updateViewport);
            observer.observe(node);
        } else {
            window.addEventListener('resize', updateViewport);
        }

        return () => {
            if (observer) observer.disconnect();
            else window.removeEventListener('resize', updateViewport);
        };
    }, [showImageModal, imageModalTab]);

    useEffect(() => {
        if (!showImageModal || refSelectionMode !== 'assets') return;
        const node = imageRefPickerViewportRef.current;
        if (!node) return;

        const updateViewport = () => {
            setImageRefPickerViewportSize({
                width: node.clientWidth || 0,
                height: node.clientHeight || 0,
            });
        };

        updateViewport();
        let observer;
        if (typeof ResizeObserver !== 'undefined') {
            observer = new ResizeObserver(updateViewport);
            observer.observe(node);
        } else {
            window.addEventListener('resize', updateViewport);
        }

        return () => {
            if (observer) observer.disconnect();
            else window.removeEventListener('resize', updateViewport);
        };
    }, [showImageModal, refSelectionMode]);

    useEffect(() => {
        setImageLibraryScrollTop(0);
        setImageRefPickerScrollTop(0);
        const libraryNode = imageLibraryViewportRef.current;
        if (libraryNode) libraryNode.scrollTop = 0;
        const pickerNode = imageRefPickerViewportRef.current;
        if (pickerNode) pickerNode.scrollTop = 0;
    }, [assetKeyword, assetProjectFilter, assetImageTypeFilter, filteredAssets.length]);

    // Image Handlers
    const handleSelectAsset = async (asset, replaceAnchor = true) => {
        const selectedUrl = String(asset?.url || '').trim();
        if (!selectedUrl) {
            showSubjectNotification(t('该素材没有可用图片地址。', 'This asset has no usable image URL.'), 'warning');
            return null;
        }
        if (isSelfEntityAsset(asset)) {
            showSubjectNotification(t('不能选择当前主体自身作为依赖/复用源。', 'Cannot select the current subject itself as a dependency or reuse source.'), 'warning');
            return null;
        }
        if (assetReuseBusy) return null;

        let extraFields = {};
        if (replaceAnchor) {
            const assetEntityId = getAssetEntityId(asset);
            if (assetEntityId) {
                const sourceEntity = allEntities?.find((e) => String(e.id) === String(assetEntityId));
                if (sourceEntity && typeof sourceEntity.anchor_description === 'string') {
                    extraFields.anchor_description = sourceEntity.anchor_description;
                }
            }
        }

        setAssetReuseBusy(true);
        try {
            // Library reuse only rebinds image (+ optional anchor). Reverse analysis is for upload/URL import.
            const updatedEntity = await updateEntityImage(selectedUrl, false, null, {
                skipAnalyze: true,
                extraFields,
                notify: true,
            });
            if (!updatedEntity) return null;

            if (imageSelectAction === 'sync_prompt') {
                setShowImageModal(false);
                return updatedEntity;
            }

            if (imageSelectAction === 'rewrite_and_regenerate') {
                setShowImageModal(false);
                await handleReconstructEntityAsset(updatedEntity);
                return updatedEntity;
            }

            setShowImageModal(false);
            return updatedEntity;
        } finally {
            setAssetReuseBusy(false);
        }
    };

    const handleUpload = async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        setUploadState('uploading');
        try {
            const asset = await uploadAsset(file);
            // Before calling updateEntityImage, change state to analyzing
            // Actually wait, let's look at updateEntityImage. It does:
            // 1. dbUpdate (fast)
            // 2. if (!skipAnalyze), handleAnalyzeEntity (slow)
            // It calls handleAnalyzeEntity inside updateEntityImage if we don't pass skipAnalyze.
            // But how do we change state to analyzing? Let's do it before updateEntityImage 
            // and assume it spends most of its time in analysis. Or maybe we can split it.
            // Wait, we can just pass skipAnalyze=true to updateEntityImage, and call handleAnalyzeEntity ourselves here! Let's do that!
            const updatedEntity = await updateEntityImage(asset.url, false, null, { skipAnalyze: true });
            
            if (updatedEntity) {
                setUploadState('analyzing');
                const analyzed = await handleAnalyzeEntity(updatedEntity);
                if (!analyzed) {
                    setUploadState('idle');
                    return;
                }
                setUploadState('completed');
                setTimeout(() => {
                    setShowImageModal(false);
                    setUploadState('idle');
                }, 1500);
            } else {
                setUploadState('idle');
            }
        } catch (e) {
            console.error(e);
            setUploadState('idle');
        } 
    };

    const submittedImagePromptKind = (entity, promptText) => {
        const text = String(promptText || '');
        if (isMainEnvironmentEntity(entity)) return 'main';
        if (text.includes('只切割') || text.includes('不要重切宫格')) return 'crop';
        if (isGridCropDerivedEntity(entity)) return 'regen';
        return 'derived';
    };

    const rememberSubmittedImagePrompt = (entity, promptText, kind) => {
        const entityId = String(entity?.id || '').trim();
        const value = String(promptText || '').trim();
        if (!entityId || entityId === 'new' || !value || !isEnvironmentEntity(entity)) return;
        const attrs = parseEntityCustomAttributes(entity);
        if (
            String(attrs.last_submitted_image_prompt || '').trim() === value
            && String(attrs.last_submitted_image_prompt_kind || '') === kind
        ) {
            return;
        }
        updateEntity(entityId, {
            last_submitted_image_prompt: value,
            last_submitted_image_prompt_kind: kind,
        }).then((saved) => {
            const nextAttrs = {
                ...attrs,
                ...(saved?.custom_attributes && typeof saved.custom_attributes === 'object' ? saved.custom_attributes : {}),
                last_submitted_image_prompt: value,
                last_submitted_image_prompt_kind: kind,
            };
            applyEntityLocalPatch(entityId, { custom_attributes: nextAttrs });
        }).catch((error) => console.error(error));
    };

    const handleGenerate = async (entityOverride = null, customRefs = null, customPrompt = null, extraProviderOptions = null, generationOptions = null) => {
        const activeEntity = entityOverride || selectedEntity;
        const imageEditOnly = Boolean(generationOptions?.imageEditOnly);
        if (generating || !!(activeEntity?.id && subjectImageJobs[String(activeEntity.id)])) {
            if (imageEditOnly) {
                showSubjectNotification(
                    t('当前图片还在生成，这次改图没有发出。等这张图完成后再检查一次。', 'This image is still generating, so the edit was not sent. Check again after it finishes.'),
                    'warning'
                );
            }
            return;
        }
        const targetEntityId = Number(activeEntity?.id || 0);
        if (!Number.isFinite(targetEntityId) || targetEntityId <= 0) return;
        const targetEntityName = String(activeEntity?.name || activeEntity?.name_en || targetEntityId);
        const selectedLangPrompt = getEntityPromptByLang(activeEntity, 'cn');
        const draftPrompt = String(promptDrafts?.cn || '').trim();
        const promptToUse = imageEditOnly
            ? String(customPrompt || '').trim()
            : promptForDerivedGeneration(
                activeEntity,
                customPrompt || String(draftPrompt || selectedLangPrompt || '').trim()
            );
        if (!promptToUse) return;

        const entityNameMap = buildEntityNameMap(allEntities);
        const omitDependencyEntityIds = new Set(
            (generationOptions?.omitDependencyEntityIds || []).map((id) => String(id || '').trim()).filter(Boolean)
        );
        const negativePromptOverride = String(generationOptions?.negativePromptOverride || '').trim();
        const promptEntity = negativePromptOverride
            ? {
                ...activeEntity,
                negative_prompt_en: negativePromptOverride,
                custom_attributes: {
                    ...parseEntityCustomAttributes(activeEntity),
                    negative_prompt_en: negativePromptOverride,
                },
            }
            : activeEntity;
        const excludedDepKeySet = new Set(
            (excludedVisualDepKeys || []).map((key) => String(key || '').trim()).filter(Boolean)
        );
        const episodeNumberOf = dependencyEpisodeNumberOf(episodes);
        const missingDependencyTargets = getMissingVisualDependencyTargets(
            activeEntity,
            allEntities,
            (target) => target?.image_url,
            entityNameMap,
            episodeNumberOf
        ).filter(({ token }) => !excludedDepKeySet.has(String(token || '').trim()));
        const qualityRegen = Boolean(generationOptions?.qualityRegen);
        if (!qualityRegen && !imageEditOnly && missingDependencyTargets.length > 0) {
            const missingLabels = missingDependencyTargets.map(formatEntityDependencyLabel).join('、');
            showSubjectNotification(
                t(
                    `无法生图：以下依赖资产尚未生成图片，请先生成依赖资产：${missingLabels}`,
                    `Cannot generate image: the following dependency assets have no image yet. Generate them first: ${missingLabels}`
                ),
                'warning'
            );
            onLog?.(
                t(
                    `主体生图已阻止：${targetEntityName} 缺少依赖图片：${missingLabels}`,
                    `Subject generation blocked: ${targetEntityName} is missing dependency images: ${missingLabels}`
                ),
                'warning'
            );
            return;
        }

        setGenerating(true);
        setShowPromptLangMenu(false);

        // Use shared utility for prompt processing
        const epInfo = currentEpisode?.episode_info || {};
        const preferredImageSize = getEpisodePreferredImageSize(epInfo);
        // prompt likely already has suffixes appended from initialization, 
        // but we run processPrompt again in case user added new variables.
        // Use allEntities for resolution
        const derivedEnvironment = !qualityRegen && !imageEditOnly && omitsProjectStyleInjection(activeEntity);
        const processedPrompt = (qualityRegen || imageEditOnly)
            ? promptToUse
            : processPrompt(promptToUse, derivedEnvironment ? episodeInfoWithoutProjectStyle(epInfo) : epInfo, allEntities);
        const finalPrompt = (qualityRegen || imageEditOnly)
            ? processedPrompt
            : (derivedEnvironment
                ? stripProjectStyleInjection(processedPrompt)
                : prependEntityGlobalStyleToPromptHead(processedPrompt, { injectIfMissing: true }));

        const preserveStoredPrompt = Boolean(generationOptions?.preserveStoredPrompt);
        if (!generationOptions?.keepPromptDraft && !qualityRegen && !preserveStoredPrompt && !imageEditOnly) {
            // Update UI to show processed prompt (in case var replacement happened)
            setPrompt(finalPrompt);
            setPromptDrafts(prev => ({
                ...prev,
                cn: finalPrompt,
            }));
        }

        try {
            // Resolve Visual Dependencies
            const depUrls = [];
            if (activeEntity && activeEntity.visual_dependencies) {
                 const deps = parseVisualDependencies(activeEntity.visual_dependencies);
                 deps.forEach(dep => {
                     if (excludedDepKeySet.has(String(dep || '').trim())) return;
                     const target = resolveDependencyEntity(
                         dep,
                         allEntities,
                         activeEntity?.episode_id || currentEpisode?.id,
                         episodeNumberOf
                     );
                     if (target && omitDependencyEntityIds.has(String(target.id || ''))) return;

                     if (target && target.image_url) {
                         const refUrl = derivedDependencyImageUrl(activeEntity, target, allEntities);
                         if (refUrl) depUrls.push(refUrl);
                     }
                 });
            }

            // Combine manual ref and auto-refs
            const allRefs = [];
            if (customRefs && customRefs.length > 0) {
                customRefs.forEach(ref => {
                    const url = typeof ref === 'object' ? ref.url : String(ref);
                    if (url) allRefs.push(url);
                });
            } else if (!imageEditOnly && refImage?.url) {
                allRefs.push(refImage.url);
            }
            if (!qualityRegen && !imageEditOnly && depUrls.length > 0) allRefs.push(...depUrls);
            if (!qualityRegen && !imageEditOnly) {
                collectPromoSourceImageUrls(activeEntity, project?.global_info).forEach((url) => allRefs.push(url));
            }
            
            // Deduplicate. Angle derivatives never send the whole four-grid.
            let uniqueRefs = [...new Set(allRefs)];
            if (!qualityRegen && !imageEditOnly) {
                uniqueRefs = await applyCroppedCellReference(activeEntity, allEntities, uniqueRefs);
            }

            if (!qualityRegen && !imageEditOnly && whiteModelAsReference && isMainEnvironmentEntity(activeEntity)) {
                const laidOut = applyWhiteModelQuadReference('', uniqueRefs, activeEntity);
                uniqueRefs = laidOut.refs;
            }

            if (onLog) {
                onLog(
                    `Subject generation refs: manual_ref=${refImage?.url ? 'yes' : 'no'}, dependency_refs=${depUrls.length}, excluded_deps=${excludedDepKeySet.size}, total_unique=${uniqueRefs.length}`,
                    'process'
                );
            }

            let effectiveFinalPrompt = finalPrompt;
            let effectivePromptToUse = promptToUse;
            if (inheritAppearance && uniqueRefs.some((url) => url !== whiteModelReferenceUrl(activeEntity)) && !imageEditOnly) {
                effectiveFinalPrompt = effectiveFinalPrompt.replace(/【相貌】[\s\S]*?【\/相貌】/g, '【相貌】根据参考图生成【/相貌】');
                effectivePromptToUse = effectivePromptToUse.replace(/【相貌】[\s\S]*?【\/相貌】/g, '【相貌】根据参考图生成【/相貌】');
            }

            let imagePrompt = (!qualityRegen && !imageEditOnly && isMainEnvironmentEntity(activeEntity))
                ? applyQuadProportionLocks(quadImagePrompt(effectiveFinalPrompt), activeEntity)
                : effectiveFinalPrompt;
            if (!qualityRegen && !imageEditOnly && whiteModelAsReference && isMainEnvironmentEntity(activeEntity)) {
                imagePrompt = applyWhiteModelQuadReference(imagePrompt, uniqueRefs, activeEntity).prompt;
            }
            const { prompt: submissionPrompt, negative_prompt: entityNegativePrompt } = imageEditOnly
                ? { prompt: String(imagePrompt || '').trim(), negative_prompt: '' }
                : buildEntityImageGenerationPrompts(
                    imagePrompt,
                    effectivePromptToUse,
                    promptEntity,
                    allEntities
                );

            const submitResult = await submitImageGenerationJob(submissionPrompt, null, uniqueRefs.length > 0 ? uniqueRefs : null, {
                function_name: (uniqueRefs && uniqueRefs.length > 0) ? 'generate_subjects_i2i' : 'generate_subjects_t2i',
                project_id: projectId,
                episode_id: currentEpisode?.id,
                entity_id: targetEntityId,
                entity_name: activeEntity?.name || activeEntity?.name_en,
                subject_name: activeEntity?.name || activeEntity?.name_en,
                subject_type: activeEntity?.type,
                entity_type: activeEntity?.type,
                prompt_language: effectivePromptSubmitLang,
                asset_type: 'subject',
                ...(preferredImageSize ? { image_size: preferredImageSize } : {}),
                ...(!qualityRegen && !imageEditOnly && whiteModelAsReference && isMainEnvironmentEntity(activeEntity) && whiteModelReferenceUrl(activeEntity)
                    ? { aspect_ratio: '16:9' }
                    : {}),
                negative_prompt: entityNegativePrompt,
                ...(extraProviderOptions || {}),
                ...(imageEditOnly ? { image_edit_only: true } : {}),
            });

            const jobId = String(submitResult?.job_id || '').trim();
            if (!jobId) throw new Error('Missing image job id');
            if (!qualityRegen && !generationOptions?.preserveStoredPrompt) {
                rememberSubmittedImagePrompt(activeEntity, submissionPrompt, submittedImagePromptKind(activeEntity, submissionPrompt));
            }

            if (isMountedRef.current) {
                updateSubjectImageJobsAndStorage(prev => ({
                    ...(prev || {}),
                    [String(targetEntityId)]: {
                        jobId,
                        status: 'queued',
                        startedAt: Date.now(),
                        entityName: targetEntityName,
                        ...buildSubjectJobMeta(targetEntityId, 'generate'),
                    },
                }));
            }

            if (onLog) onLog(`Subject generation started in background: entity=${targetEntityName}, job_id=${jobId}`, 'process');
        } catch (e) {
            console.error(e);
            alert("Generation Failed: " + (e.response?.data?.detail || e.message));
        } finally {
            if (isMountedRef.current) {
                setGenerating(false);
            }
        }
    };

    const derivedGridRegenErrorText = (errorCode) => {
        if (errorCode === 'missing_angle') {
            return t('这个衍生环境没有可识别的度数，无法按宫格重生。', 'This derived environment has no recognizable view angle, so grid regen is unavailable.');
        }
        if (errorCode === 'missing_main') {
            return t('找不到所属主环境，无法拆出对应宫格提示词。', 'The owning main environment was not found, so the grid prompt cannot be extracted.');
        }
        if (errorCode === 'missing_main_prompt') {
            return t('所属主环境还没有四宫格提示词。', 'The main environment does not have a four-grid prompt yet.');
        }
        if (errorCode === 'missing_cell') {
            return t('主环境提示词里拆不出这一格的正文。', 'The matching grid-cell prompt could not be extracted from the main environment prompt.');
        }
        if (errorCode === 'missing_main_image') {
            return t('所属主环境还没有图片，无法参照对应宫格。', 'The main environment has no image yet, so that grid cell cannot be used as a reference.');
        }
        return t('暂时不能按宫格重生。', 'Grid regen is unavailable right now.');
    };

    const cropMainEnvironmentGridCell = useCallback(async (image, imageUrl, position) => {
        const sourceWidth = Number(image.naturalWidth || image.width || 0);
        const sourceHeight = Number(image.naturalHeight || image.height || 0);
        if (!sourceWidth || !sourceHeight) {
            throw new Error('main environment image dimensions unavailable');
        }
        const rect = gridCropPixels(sourceWidth, sourceHeight, position);
        const canvas = document.createElement('canvas');
        canvas.width = rect.width;
        canvas.height = rect.height;
        const context = canvas.getContext('2d');
        if (!context) throw new Error('canvas context unavailable');
        context.drawImage(image, rect.x, rect.y, rect.width, rect.height, 0, 0, rect.width, rect.height);
        const outBlob = await new Promise((resolve, reject) => {
            canvas.toBlob((value) => {
                if (!value) {
                    reject(new Error('failed to encode grid cell'));
                    return;
                }
                resolve(value);
            }, 'image/jpeg', 0.95);
        });
        const positionCode = { 左上: 'tl', 右上: 'tr', 左下: 'bl', 右下: 'br' }[position] || 'cell';
        const uniqueName = `grid-cell-${positionCode}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}.jpg`;
        const file = new File([outBlob], uniqueName, { type: 'image/jpeg' });
        const uploaded = await uploadAsset(file, {
            asset_type: 'quad_cell',
            source_asset_url: imageUrl,
            remark: 'derived_grid_regen_ref',
        });
        const url = String(uploaded?.url || '').trim();
        if (!url) throw new Error('grid cell upload missing url');
        return url;
    }, [uploadAsset]);

    const persistMainEnvironmentQuadCells = useCallback(async (mainEntity, imageUrl, options = null) => {
        const force = Boolean(options?.force);
        let sourceUrl = String(imageUrl || mainEntity?.image_url || '').trim();
        const storedSheet = quadSheetImageUrl(mainEntity);
        if (storedSheet && entityImageMatchesQuadCell(mainEntity, sourceUrl) && !sameMediaUrl(storedSheet, sourceUrl)) {
            sourceUrl = storedSheet;
        }
        const mainId = String(mainEntity?.id || '').trim();
        if (!mainId || mainId === 'new' || !sourceUrl) return null;
        const cacheKey = `${mainId}::${sourceUrl}`;
        const inflight = quadCellInflightRef.current[cacheKey];
        if (inflight) return inflight;
        const job = (async () => {
            const portrait = String(mainEntity?.image_url || '').trim();
            if (entityImageMatchesQuadCell(mainEntity, portrait) && !sameMediaUrl(portrait, sourceUrl)) {
                const restored = await updateEntity(mainId, {
                    image_url: sourceUrl,
                    quad_sheet_image_url: sourceUrl,
                });
                const restoredUrl = String(restored?.image_url || '').trim();
                const displayUrl = restoredUrl && sameMediaUrl(restoredUrl, sourceUrl) && !entityImageMatchesQuadCell(mainEntity, restoredUrl)
                    ? restoredUrl
                    : sourceUrl;
                const nextAttrs = {
                    ...parseEntityCustomAttributes(mainEntity),
                    ...(restored?.custom_attributes && typeof restored.custom_attributes === 'object' ? restored.custom_attributes : {}),
                    quad_sheet_image_url: sourceUrl,
                };
                applyEntityLocalPatch(mainId, { custom_attributes: nextAttrs, image_url: displayUrl });
                allEntitiesRef.current = (allEntitiesRef.current || []).map((item) => (
                    String(item?.id) === mainId
                        ? { ...item, image_url: displayUrl, custom_attributes: nextAttrs }
                        : item
                ));
            }
            const cached = quadCellStoreRef.current.get(cacheKey);
            const cachedReady = cached && QUAD_CELL_POSITIONS.every((position) => {
                const url = String(cached[position] || '').trim();
                return url && !isCollidingGridCellUrl(url);
            });
            if (!cachedReady && cached) quadCellStoreRef.current.delete(cacheKey);
            if (!force && cachedReady) return cached;
            const stored = readQuadCellImages(mainEntity, sourceUrl);
            if (!force && stored && QUAD_CELL_POSITIONS.every((position) => stored[position])) {
                quadCellStoreRef.current.set(cacheKey, stored);
                return stored;
            }
            const mainName = mainEntity?.name || mainEntity?.name_en || mainId;
            onLog?.(
                t(
                    `正在把主环境四宫格裁成四张并保存：${mainName}`,
                    `Cropping the main-environment four-grid into four images: ${mainName}`
                ),
                'process'
            );
            const sheetImage = await decodeImageBlob(await downloadMainEnvironmentImage(sourceUrl));
            const entries = await Promise.all(QUAD_CELL_POSITIONS.map(async (position) => {
                const url = await cropMainEnvironmentGridCell(sheetImage, sourceUrl, position);
                return [position, url];
            }));
            const cells = Object.fromEntries(entries);
            const sheetRecord = { source_url: sourceUrl, cells };
            const saved = await updateEntity(mainId, {
                image_url: sourceUrl,
                quad_sheet_image_url: sourceUrl,
                quad_cell_images: sheetRecord,
            });
            const returnedUrl = String(saved?.image_url || '').trim();
            const returnedIsCell = entityImageMatchesQuadCell(
                { type: 'environment', custom_attributes: { quad_cell_images: sheetRecord, quad_sheet_image_url: sourceUrl } },
                returnedUrl,
            );
            const displayUrl = returnedUrl && !returnedIsCell && sameMediaUrl(returnedUrl, sourceUrl)
                ? returnedUrl
                : sourceUrl;
            quadCellStoreRef.current.set(cacheKey, cells);
            const nextAttrs = {
                ...parseEntityCustomAttributes(mainEntity),
                ...(saved?.custom_attributes && typeof saved.custom_attributes === 'object' ? saved.custom_attributes : {}),
                quad_sheet_image_url: sourceUrl,
                quad_cell_images: sheetRecord,
            };
            applyEntityLocalPatch(mainId, { custom_attributes: nextAttrs, image_url: displayUrl });
            allEntitiesRef.current = (allEntitiesRef.current || []).map((item) => (
                String(item?.id) === mainId
                    ? { ...item, image_url: displayUrl, custom_attributes: nextAttrs }
                    : item
            ));
            onLog?.(
                t(
                    `已保存四张宫格：${mainName}`,
                    `Saved the four grid cells: ${mainName}`
                ),
                'success'
            );
            return cells;
        })();
        quadCellInflightRef.current[cacheKey] = job;
        try {
            return await job;
        } finally {
            if (quadCellInflightRef.current[cacheKey] === job) {
                delete quadCellInflightRef.current[cacheKey];
            }
        }
    }, [applyEntityLocalPatch, cropMainEnvironmentGridCell, onLog, t]);

    const splitMainEnvironmentQuad = useCallback(async (entity) => {
        const entityId = String(entity?.id || '').trim();
        if (!entityId || entityId === 'new' || quadSplitEntityId) return;
        setQuadSplitEntityId(entityId);
        try {
            const cells = await persistMainEnvironmentQuadCells(entity, entity?.image_url, { force: true });
            if (!cells || !QUAD_CELL_POSITIONS.every((position) => String(cells[position] || '').trim())) {
                const message = t('四宫格没有裁成四张。', 'The four-grid was not cropped into four images.');
                showSubjectNotification(message, 'warning');
                return;
            }
            showSubjectNotification(t('四张宫格已保存，可在主体信息里打开。', 'The four grid cells are saved and can be opened from subject info.'), 'success');
        } catch (error) {
            const detail = String(error?.response?.data?.detail || error?.message || t('未知错误', 'Unknown error')).trim();
            const message = t(`拆切四宫格失败：${detail}`, `Four-grid split failed: ${detail}`);
            showSubjectNotification(message, 'error');
            onLog?.(message, 'error');
        } finally {
            setQuadSplitEntityId('');
        }
    }, [onLog, persistMainEnvironmentQuadCells, quadSplitEntityId, showSubjectNotification, t]);

    const ensureMainQuadCellUrl = useCallback(async (mainEntity, position, sourceUrl) => {
        const stablePosition = String(position || '').trim();
        const stableSource = String(sourceUrl || mainEntity?.image_url || '').trim();
        const mainId = String(mainEntity?.id || '').trim();
        if (!stablePosition || !stableSource || !mainId) return '';
        const cacheKey = `${mainId}::${stableSource}`;
        const cached = quadCellStoreRef.current.get(cacheKey);
        const cachedUrl = String(cached?.[stablePosition] || '').trim();
        if (cachedUrl && !isCollidingGridCellUrl(cachedUrl)) return cachedUrl;
        if (cachedUrl) quadCellStoreRef.current.delete(cacheKey);
        const stored = readQuadCellImages(mainEntity, stableSource);
        if (stored?.[stablePosition]) {
            quadCellStoreRef.current.set(cacheKey, { ...(cached || {}), ...stored });
            return stored[stablePosition];
        }
        onLog?.(
            t(
                `缺少${stablePosition}宫格文件，正在重新裁剪并保存。`,
                `The ${stablePosition} grid file is missing. Cropping and saving it again.`
            ),
            'process'
        );
        const cells = await persistMainEnvironmentQuadCells(
            { ...mainEntity, image_url: stableSource },
            stableSource
        );
        return String(cells?.[stablePosition] || '').trim();
    }, [onLog, persistMainEnvironmentQuadCells, t]);

    const applyCroppedCellReference = useCallback(async (entity, entities, refs) => {
        if (!usesCroppedCellReference(entity)) return refs || [];
        const quadUrls = (entities || [])
            .filter((item) => isMainEnvironmentEntity(item))
            .map((item) => String(item?.image_url || '').trim())
            .filter(Boolean);
        const withoutQuad = (refs || []).filter((url) => !quadUrls.some((quadUrl) => sameMediaUrl(url, quadUrl)));
        const droppedQuad = withoutQuad.length !== (refs || []).length;
        let plan = planDerivedCellReference(entity, entities);
        if (!plan?.ok) {
            const quadDep = getEntityVisualDependencyTargets(entity, entities, null, dependencyEpisodeNumberOf(episodes))
                .map((row) => row.entity)
                .find((item) => isMainEnvironmentEntity(item) && String(item?.image_url || '').trim());
            const angle = resolveDerivedViewAngle(entity);
            if (quadDep && angle != null) {
                const crop = resolveGridForAngle(angle, quadDep.generation_prompt_cn || '');
                plan = { ok: true, mainEntity: quadDep, position: crop.position, angle: crop.angle, grid: crop.grid };
            }
        }
        const mainEntity = plan?.mainEntity;
        const mainUrl = String(mainEntity?.image_url || '').trim();
        if (!plan?.ok || !mainUrl || !plan.position) {
            if (droppedQuad) {
                throw new Error(t('对应宫格没有裁出来。', 'The matching grid cell could not be cropped.'));
            }
            return withoutQuad;
        }
        const cropUrl = await ensureMainQuadCellUrl(mainEntity, plan.position, mainUrl);
        if (!cropUrl) {
            throw new Error(t('对应宫格没有裁出来。', 'The matching grid cell could not be cropped.'));
        }
        const kept = withoutQuad;
        onLog?.(
            t(
                `衍生环境生图参考图用裁出的${plan.grid || plan.position}：${entity?.name || entity?.name_en || ''}`,
                `Derived environment generation uses the cropped ${plan.grid || plan.position}: ${entity?.name || entity?.name_en || ''}`
            ),
            'process'
        );
        return [cropUrl, ...kept.filter((url) => !sameMediaUrl(url, cropUrl))];
    }, [ensureMainQuadCellUrl, episodes, onLog, t]);

    onMainEnvironmentImageReadyRef.current = async (entityId, imageUrl, previewUrl) => {
        const stableId = String(entityId || '').trim();
        let sourceUrl = String(imageUrl || '').trim();
        const preview = String(previewUrl || '').trim();
        if (!stableId || !sourceUrl) return null;
        const entity = (allEntitiesRef.current || []).find((item) => String(item?.id) === stableId);
        if (!entity || !isMainEnvironmentEntity(entity)) return null;
        const storedSheet = quadSheetImageUrl(entity);
        if (storedSheet && entityImageMatchesQuadCell(entity, sourceUrl) && !sameMediaUrl(storedSheet, sourceUrl)) {
            sourceUrl = storedSheet;
        } else if (preview && entityImageMatchesQuadCell(entity, sourceUrl) && !entityImageMatchesQuadCell(entity, preview)) {
            sourceUrl = preview;
        }
        try {
            return await persistMainEnvironmentQuadCells({ ...entity, image_url: sourceUrl }, sourceUrl);
        } catch (error) {
            const detail = error?.response?.data?.detail || error?.message || t('未知错误', 'Unknown error');
            onLog?.(
                t(`主环境四宫裁剪失败：${detail}`, `Failed to crop the main-environment grid: ${detail}`),
                'warning'
            );
            return null;
        }
    };

    const gridRegenPromptFor = (entity, plan) => {
        const entityId = String(entity?.id || '').trim();
        const draft = entityId && Object.prototype.hasOwnProperty.call(gridRegenPromptDrafts, entityId)
            ? gridRegenPromptDrafts[entityId]
            : undefined;
        return resolveSubmittedGridRegenPrompt(entity, plan, draft);
    };

    const saveGridRegenPrompt = (entity, text, plan, options = {}) => {
        const entityId = String(entity?.id || '').trim();
        if (!entityId || entityId === 'new') return Promise.resolve(false);
        const inflight = gridRegenSaveFlightRef.current[entityId];
        if (inflight) return inflight;
        const job = saveGridRegenPromptNow(entity, text, plan, options);
        gridRegenSaveFlightRef.current[entityId] = job;
        job.finally(() => {
            if (gridRegenSaveFlightRef.current[entityId] === job) {
                delete gridRegenSaveFlightRef.current[entityId];
            }
        });
        return job;
    };

    const saveGridRegenPromptNow = async (entity, text, plan, { notify = false } = {}) => {
        const entityId = String(entity?.id || '').trim();
        if (!entityId || entityId === 'new') return false;
        const value = String(text || '').trim();
        const built = String(plan?.regenPrompt || '').trim();
        if (!value) {
            showSubjectNotification(t('重生修正提示词不能为空。', 'The regen prompt cannot be empty.'), 'warning');
            return false;
        }
        const payloadValue = value === built ? null : value;
        const current = readSavedGridRegenPrompt(entity);
        if ((payloadValue || '') === current) {
            gridRegenPromptDirtyRef.current[entityId] = false;
            if (notify) {
                showSubjectNotification(t('重生修正提示词已保存。', 'Regen prompt saved.'), 'success');
            }
            return true;
        }
        setGridRegenPromptSaving(true);
        try {
            const saved = await updateEntity(entityId, { grid_regen_prompt: payloadValue });
            const nextAttrs = {
                ...parseEntityCustomAttributes(entity),
                ...(saved?.custom_attributes && typeof saved.custom_attributes === 'object' ? saved.custom_attributes : {}),
            };
            if (payloadValue) nextAttrs.grid_regen_prompt = payloadValue;
            else delete nextAttrs.grid_regen_prompt;
            applyEntityLocalPatch(entityId, { custom_attributes: nextAttrs });
            gridRegenPromptDirtyRef.current[entityId] = false;
            setGridRegenPromptDrafts((prev) => ({ ...prev, [entityId]: value }));
            if (notify) {
                showSubjectNotification(t('重生修正提示词已保存。', 'Regen prompt saved.'), 'success');
            }
            return true;
        } catch (error) {
            const detail = error?.response?.data?.detail || error?.message || t('未知错误', 'Unknown error');
            showSubjectNotification(`${t('保存重生修正提示词失败', 'Failed to save regen prompt')}: ${detail}`, 'error');
            return false;
        } finally {
            if (isMountedRef.current) setGridRegenPromptSaving(false);
        }
    };

    const restoreGridRegenPrompt = async (entity, plan) => {
        const entityId = String(entity?.id || '').trim();
        const built = String(plan?.regenPrompt || '');
        if (!entityId || !built.trim()) return;
        const hadSaved = Boolean(readSavedGridRegenPrompt(entity));
        gridRegenPromptDirtyRef.current[entityId] = false;
        setGridRegenPromptDrafts((prev) => ({ ...prev, [entityId]: built }));
        if (!hadSaved) return;
        const saved = await saveGridRegenPrompt(entity, built, plan);
        if (saved) {
            showSubjectNotification(t('已恢复为拆出的原文。', 'Restored the extracted prompt.'), 'success');
        }
    };

    const renderDerivedGridRegenEditor = (entity, plan) => {
        if (derivedImageGenMode !== 'regen') return null;
        if (!plan?.ok) {
            return <div className="text-[11px] text-amber-200">{derivedGridRegenErrorText(plan?.errorCode)}</div>;
        }
        const entityId = String(entity?.id || '').trim();
        const built = String(plan.regenPrompt || '');
        const value = Object.prototype.hasOwnProperty.call(gridRegenPromptDrafts, entityId)
            ? gridRegenPromptDrafts[entityId]
            : (readSavedGridRegenPrompt(entity) || built);
        const changed = String(value || '').trim() !== built.trim();
        return (
            <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                    <div className="text-[10px] text-white/50">{plan.mainName} · {plan.grid}</div>
                    <div className="flex items-center gap-1">
                        {changed && (
                            <button
                                type="button"
                                onMouseDown={(event) => event.preventDefault()}
                                onClick={() => { void restoreGridRegenPrompt(entity, plan); }}
                                disabled={gridRegenPromptSaving}
                                className="rounded border border-white/10 bg-white/5 px-2 py-1 text-[10px] font-bold text-white/70 hover:bg-white/10 disabled:opacity-50"
                            >
                                {t('恢复拆出原文', 'Restore extracted')}
                            </button>
                        )}
                        <button
                            type="button"
                            onMouseDown={(event) => event.preventDefault()}
                            onClick={() => { void saveGridRegenPrompt(entity, value, plan, { notify: true }); }}
                            disabled={gridRegenPromptSaving || !String(value || '').trim()}
                            className="rounded border border-primary/40 bg-primary/15 px-2 py-1 text-[10px] font-bold text-primary hover:bg-primary/25 disabled:opacity-50"
                        >
                            {gridRegenPromptSaving ? t('保存中', 'Saving') : t('保存', 'Save')}
                        </button>
                    </div>
                </div>
                <textarea
                    value={value}
                    onChange={(event) => {
                        const nextText = event.target.value;
                        gridRegenPromptDirtyRef.current[entityId] = true;
                        setGridRegenPromptDrafts((prev) => ({ ...prev, [entityId]: nextText }));
                    }}
                    onBlur={(event) => { void saveGridRegenPrompt(entity, event.target.value, plan); }}
                    className="max-h-72 min-h-[9rem] w-full resize-y rounded border border-white/10 bg-black/40 p-2 text-[11px] leading-relaxed text-white/80 outline-none focus:border-primary/50"
                />
            </div>
        );
    };

    const handleGenerateFromPage = async (entityOverride = null, planOverride = null, options = null) => {
        const overrideEntity = (
            entityOverride
            && typeof entityOverride === 'object'
            && typeof entityOverride.preventDefault !== 'function'
            && entityOverride.id != null
        ) ? entityOverride : null;
        const targetEntity = overrideEntity || selectedEntity;
        if (isStateDerivedEntity(targetEntity)) {
            if (overrideEntity) {
                await handleGenerate(overrideEntity, null, getEntityPromptByLang(overrideEntity, effectivePromptSubmitLang));
            } else {
                await handleGenerate();
            }
            return;
        }
        const regenRequested = derivedImageGenMode === 'regen' && isGridCropDerivedEntity(targetEntity);
        const cropRequested = derivedImageGenMode === 'crop' && isGridCropDerivedEntity(targetEntity);
        if (!regenRequested && !cropRequested) {
            if (overrideEntity) {
                await handleGenerate(overrideEntity, null, getEntityPromptByLang(overrideEntity, effectivePromptSubmitLang));
            } else {
                await handleGenerate();
            }
            return;
        }
        if (cropRequested) {
            if (gridRegenPreparing || generating || subjectImageJobs[String(targetEntity?.id || '')]) return;
            await generateDerivedEnvironmentFromCell(targetEntity);
            return;
        }
        const plan = planOverride || planDerivedGridRegen(targetEntity, allEntities);
        if (gridRegenPreparing || generating || subjectImageJobs[String(targetEntity?.id || '')]) return;
        if (!plan?.ok) {
            showSubjectNotification(derivedGridRegenErrorText(plan?.errorCode), 'warning');
            return;
        }
        const regenPromptText = gridRegenPromptFor(targetEntity, plan);
        if (!regenPromptText) {
            showSubjectNotification(t('重生修正提示词不能为空。', 'The regen prompt cannot be empty.'), 'warning');
            return;
        }
        setGridRegenPreparing(true);
        try {
            if (gridRegenPromptDirtyRef.current[String(targetEntity?.id || '')]) {
                const saved = await saveGridRegenPrompt(targetEntity, regenPromptText, plan);
                if (!saved) return;
            }
            onLog?.(
                t(
                    `正在裁出${plan.grid}，并按该格提示词修正生成：${plan.mainName}`,
                    `Cropping ${plan.grid} and regenerating from that cell prompt: ${plan.mainName}`
                ),
                'process'
            );
            const cropUrl = await ensureMainQuadCellUrl(
                plan.mainEntity,
                plan.position,
                plan.mainEntity.image_url
            );
            const refs = [cropUrl];
            if (!options?.skipManualRef && refImage?.url) refs.push(refImage.url);
            await handleGenerate(
                targetEntity,
                refs,
                regenPromptText,
                { aspect_ratio: '16:9' },
                {
                    omitDependencyEntityIds: [plan.mainEntity.id],
                    negativePromptOverride: DERIVED_GRID_REGEN_NEGATIVE,
                    keepPromptDraft: true,
                }
            );
        } catch (error) {
            const detail = error?.response?.data?.detail || error?.message || t('未知错误', 'Unknown error');
            showSubjectNotification(`${t('宫格重生失败', 'Grid regen failed')}: ${detail}`, 'error');
            onLog?.(t(`宫格重生失败：${detail}`, `Grid regen failed: ${detail}`), 'error');
        } finally {
            if (isMountedRef.current) setGridRegenPreparing(false);
        }
    };

    const sealCellEditInstruction = (instruction) => {
        let text = String(instruction || '').trim();
        if (!text) return '';
        if (text.includes('不要重画整张四宫') && text.includes('保持原图不动')) return text;
        const angles = [];
        for (const match of text.matchAll(/(0|90|180|270)度格/g)) {
            if (!angles.includes(match[1])) angles.push(match[1]);
        }
        if (!text.endsWith('。')) text += '。';
        if (angles.length > 1) {
            const named = angles.map((angle) => `${angle}度格`).join('、');
            text += `只改${named}里点名的这几处。其余格子、格线、角标、没有点名的主体、光色和构图都保持原图不动。不要重画整张四宫。`;
            return text;
        }
        if (!text.includes('只改这一格里点名的这一处')) {
            text += '只改这一格里点名的这一处。另外三格、格线、角标、没有点名的主体、光色和构图都保持原图不动。不要重画整张四宫。';
        }
        return text;
    };

    const submitAdvancedLocalModify = async (entity, instruction, options = null) => {
        const appended = String(instruction || '').trim();
        const target = entity || viewingEntity;
        const sourceUrl = String(target?.image_url || '').trim();
        if (!appended || !target) return;
        if (!sourceUrl) {
            showSubjectNotification(
                t('还没有原图，无法局部修改。', 'There is no source image to edit.'),
                'warning'
            );
            return;
        }
        setIsAdvancedLocalModifying(true);
        try {
            const base = String(target?.generation_prompt_cn || '');
            const quadEdit = isEnvironmentEntity(target) && /四向拼图|2×2|四宫格/.test(base);
            let whiteModel = options?.whiteModel || null;
            if (!whiteModel && /白模/.test(appended)) {
                whiteModel = consistencyWhiteModel(target, allEntitiesRef.current || allEntities);
            }
            const whiteModelUrl = String(whiteModel?.url || '').trim();
            const editInstruction = withWhiteModelEditInstruction(
                quadEdit ? sealCellEditInstruction(appended) : appended,
                whiteModelUrl && whiteModelUrl !== sourceUrl ? whiteModel : null
            );
            const refs = [{ url: sourceUrl, type: 'image', weight: 0.8 }];
            if (whiteModelUrl && whiteModelUrl !== sourceUrl && editInstruction.includes('白模')) {
                refs.push({ url: whiteModelUrl, type: 'image', weight: 0.55 });
            }
            if (onLog) {
                onLog(
                    refs.length > 1
                        ? t('按原图修改，白模只锁定主体朝向。', 'Editing the current image. The white model locks subject facing only.')
                        : t('按当前画面做图生图修改，只提交输入框里的修改指令。', 'Editing the current image. Only the instruction in the text box is submitted.'),
                    'info'
                );
            }
            await handleGenerate(
                target,
                refs,
                editInstruction,
                null,
                { preserveStoredPrompt: true, imageEditOnly: true }
            );
        } finally {
            setIsAdvancedLocalModifying(false);
        }
    };

    const ASSET_QUALITY_REGEN_PROMPT = '以参考图为唯一依据，只提高分辨率和清晰度，重新输出同一张图。主体、姿态、表情、服装、道具、环境、文字、颜色、光影、构图和所有细节都保持与参考图一致。不新增、不删除、不替换、不改写任何内容。';

    const submitAssetQualityRegen = async (entity, options = null) => {
        const target = entity || viewingEntity;
        const sourceUrl = String(options?.sourceUrl || target?.image_url || '').trim();
        if (!target || !sourceUrl) {
            showSubjectNotification(
                t('还没有原图，无法提质重生。', 'There is no source image to enhance.'),
                'warning'
            );
            return;
        }
        const currentSize = getEpisodePreferredImageSize(currentEpisode?.episode_info || {});
        const nextSize = bumpImageSizeOption(currentSize);
        const fidelityPrompt = ASSET_QUALITY_REGEN_PROMPT;
        if (onLog) {
            onLog(
                t(`正在提质重生，分辨率提升到 ${nextSize}，画面内容保持不变。`, `Enhancing the current image to ${nextSize} without changing its content.`),
                'process'
            );
        }
        await handleGenerate(
            target,
            [{ url: sourceUrl, type: 'image', weight: 1 }],
            fidelityPrompt,
            { image_size: nextSize },
            { qualityRegen: true, keepPromptDraft: true }
        );
    };

    const consistencyDetailText = (error) => {
        const detail = error?.response?.data?.detail;
        if (typeof detail === 'string' && detail.trim()) return detail.trim();
        if (detail && typeof detail === 'object') {
            const message = String(detail.message || detail.detail || '').trim();
            if (message) return message;
        }
        return String(error?.message || '').trim() || t('一致性检查失败', 'Consistency check failed');
    };

    const resolveConsistencyReferenceUrl = async (entity) => {
        const own = String(entity?.image_url || '').trim();
        if (isMainEnvironmentEntity(entity) || isStateDerivedEntity(entity) || !isGridCropDerivedEntity(entity)) return own;
        const plan = planDerivedGridCell(entity, allEntities);
        if (!plan?.ok) {
            throw new Error(derivedGridRegenErrorText(plan?.errorCode));
        }
        const mainUrl = String(plan.mainEntity?.image_url || '').trim();
        return ensureMainQuadCellUrl(plan.mainEntity, plan.position, mainUrl);
    };

    const absorbEnvironmentConsistencyResult = (entity, result) => {
        const entityId = String(entity?.id || '').trim();
        const rows = Array.isArray(result?.updated) ? result.updated : [];
        rows.forEach((row) => {
            const rowId = String(row?.id || '').trim();
            if (!rowId) return;
            const patch = {};
            if (typeof row.generation_prompt_cn === 'string') patch.generation_prompt_cn = row.generation_prompt_cn;
            if (typeof row.description === 'string') patch.description = row.description;
            if (row.custom_attributes && typeof row.custom_attributes === 'object') {
                patch.custom_attributes = row.custom_attributes;
                if (Object.prototype.hasOwnProperty.call(row.custom_attributes, 'grid_regen_prompt')) {
                    setGridRegenPromptDrafts((prev) => ({
                        ...prev,
                        [rowId]: String(row.custom_attributes.grid_regen_prompt || ''),
                    }));
                }
            }
            applyEntityLocalPatch(rowId, patch);
            if (typeof row.generation_prompt_cn === 'string' && String(selectedEntity?.id) === rowId) {
                setPrompt(row.generation_prompt_cn);
                setPromptDrafts((prev) => ({ ...prev, cn: row.generation_prompt_cn }));
            }
        });
        const summary = String(result?.summary || '').trim();
        const targets = Array.isArray(result?.updated_targets) ? result.updated_targets.filter(Boolean) : [];
        const imageEditInstruction = result?.halt ? '' : String(result?.image_edit_instruction || '').trim();
        const selfRow = rows.find((row) => String(row?.id || '') === entityId);
        const nextEntity = selfRow
            ? {
                ...entity,
                ...(typeof selfRow.generation_prompt_cn === 'string' ? { generation_prompt_cn: selfRow.generation_prompt_cn } : {}),
                ...(typeof selfRow.description === 'string' ? { description: selfRow.description } : {}),
                ...(selfRow.custom_attributes && typeof selfRow.custom_attributes === 'object' ? { custom_attributes: selfRow.custom_attributes } : {}),
            }
            : entity;
        return {
            summary,
            targets,
            imageEditInstruction,
            nextEntity,
            consistent: Boolean(result?.consistent),
            status: String(result?.status || '').trim(),
            halt: Boolean(result?.halt) || String(result?.status || '').trim() === '无法核对',
        };
    };

    const stopConsistencyFlow = (entityId, absorbed, options = null) => {
        const summary = String(absorbed?.summary || '').trim();
        const text = summary
            ? `${summary}${summary.endsWith('。') ? '' : '。'}已停止，没有局部修改，也没有提质重生。`
            : t('参考图无法核对，已停止。没有局部修改，也没有提质重生。', 'The reference image could not be checked. Stopped before a local edit or a quality regen.');
        if (!options?.waitForImage) {
            setEnvironmentConsistency({ entityId, running: false, text, tone: 'error' });
            showSubjectNotification(text, 'error');
        }
        onLog?.(text, 'error');
        return text;
    };

    const adoptConsistencyWhiteModel = (result) => {
        const model = whiteModelFromConsistencyResult(result);
        if (!model?.url) return null;
        const ownerId = String(model.entityId || '').trim();
        if (ownerId) {
            const current = (allEntitiesRef.current || allEntities || []).find((row) => String(row?.id || '') === ownerId);
            if (current) {
                applyEntityLocalPatch(ownerId, {
                    custom_attributes: {
                        ...parseEntityCustomAttributes(current),
                        layout_image_url: model.url,
                    },
                });
            }
        }
        return model;
    };

    const handleEnvironmentConsistencyCheck = async (entity) => {
        const entityId = String(entity?.id || '').trim();
        if (!entityId || entityId === 'new' || !isEnvironmentEntity(entity)) return;
        if (!String(entity?.image_url || '').trim() && !isGridCropDerivedEntity(entity)) {
            showSubjectNotification(t('还没有生成图片，无法做一致性检查。', 'There is no generated image to check.'), 'warning');
            return;
        }
        const attrs = parseEntityCustomAttributes(entity);
        const prompt = String(attrs.last_submitted_image_prompt || entity?.generation_prompt_cn || '').trim();
        if (!prompt && !isGridCropDerivedEntity(entity)) {
            showSubjectNotification(t('没有可对照的生成提示词。', 'There is no generation prompt to compare.'), 'warning');
            return;
        }
        setEnvironmentConsistency({ entityId, running: true, text: '', tone: '' });
        const note = String(consistencyNotes[entityId] || '').trim();
        let referenceImageUrl = '';
        try {
            referenceImageUrl = await resolveConsistencyReferenceUrl(entity);
        } catch (error) {
            const message = String(error?.message || '').trim() || t('一致性检查失败', 'Consistency check failed');
            setEnvironmentConsistency({ entityId, running: false, text: message, tone: 'error' });
            showSubjectNotification(message, 'error');
            return;
        }
        if (!referenceImageUrl) {
            const message = t('还没有可提交的当前图片。', 'There is no current image to submit.');
            setEnvironmentConsistency({ entityId, running: false, text: message, tone: 'error' });
            showSubjectNotification(message, 'warning');
            return;
        }
        try {
            const library = allEntitiesRef.current || allEntities;
            const whiteModel = consistencyWhiteModel(entity, library);
            if (!whiteModel?.url) {
                setEnvironmentConsistency({
                    entityId,
                    running: true,
                    text: t('还没有白模，先按开篇生成白模，再核对朝向。', 'No white model yet. Generating one from the opening, then checking facing.'),
                    tone: '',
                });
            }
            const result = await checkEnvironmentImageConsistency(entityId, {
                prompt,
                note,
                imageUrl: referenceImageUrl,
                whiteModelUrl: whiteModel?.url || '',
                whiteModelScope: whiteModel?.scope || '',
                whiteModelPosition: whiteModel?.position || '',
            });
            const absorbed = absorbEnvironmentConsistencyResult(entity, result);
            const checkedModel = adoptConsistencyWhiteModel(result) || whiteModel;
            if (absorbed.halt) {
                stopConsistencyFlow(entityId, absorbed);
                return;
            }
            const { summary, targets, imageEditInstruction, nextEntity } = absorbed;
            if (!imageEditInstruction) {
                const text = result?.consistent
                    ? (summary || t('图片与主环境开篇一致，不用改图。', 'The image matches the main-environment opening, so no edit is needed.'))
                    : `${summary || t('已按主环境开篇更新宫格或衍生提示词。图片本身不用改。', 'Grid cells or the derived prompt were updated. The image itself does not need an edit.')}${targets.length ? `（${targets.join('、')}）` : ''}`;
                setEnvironmentConsistency({ entityId, running: false, text, tone: result?.consistent ? 'ok' : 'changed' });
                showSubjectNotification(text, 'success');
                return;
            }
            const editText = withWhiteModelEditInstruction(imageEditInstruction, checkedModel);
            const text = summary || t('已按差异生成改图指令，正在局部修改图片。', 'Built an edit instruction from the differences and started a local image edit.');
            setAdvancedInstruction(editText);
            setEnvironmentConsistency({ entityId, running: false, text, tone: 'changed' });
            showSubjectNotification(text, 'success');
            await submitAdvancedLocalModify(nextEntity, editText, { whiteModel: checkedModel });
        } catch (error) {
            const message = consistencyDetailText(error);
            setEnvironmentConsistency({ entityId, running: false, text: message, tone: 'error' });
            showSubjectNotification(message, 'error');
        }
    };

    const generateDerivedEnvironmentFromCell = async (entity, options = null) => {
        const waitForImage = Boolean(options?.waitForImage);
        const entities = options?.entities || allEntitiesRef.current || allEntities;
        const plan = options?.plan?.ok ? options.plan : planDerivedGridCell(entity, entities);
        const entityId = String(entity?.id || '').trim();
        const entityName = entity?.name || entity?.name_en || entityId;
        if (!plan?.ok) {
            const message = derivedGridRegenErrorText(plan?.errorCode);
            if (!waitForImage) showSubjectNotification(message, 'warning');
            return waitForImage
                ? { skippedGridRegen: true, cropPipeline: true, regenErrorCode: plan?.errorCode || 'unavailable' }
                : { ok: false, errorCode: plan?.errorCode };
        }
        const prompt = String(entity?.generation_prompt_cn || '').trim();
        const mainUrl = String(plan.mainEntity?.image_url || '').trim();
        if (!waitForImage) setGridRegenPreparing(true);
        try {
            const cropUrl = await ensureMainQuadCellUrl(plan.mainEntity, plan.position, mainUrl);
            if (!cropUrl) {
                throw new Error(t('对应宫格没有裁出来。', 'The matching grid cell could not be cropped.'));
            }
            onLog?.(
                t(
                    `正在用裁出的${plan.grid || plan.position}做一致性检查：${entityName}`,
                    `Checking ${entityName} against the cropped ${plan.grid || plan.position}.`
                ),
                'process'
            );
            const library = entities || allEntitiesRef.current || allEntities;
            const whiteModel = consistencyWhiteModel(entity, library);
            const whiteUrl = String(whiteModel?.url || '').trim();
            const facingModel = whiteUrl && whiteUrl !== cropUrl ? whiteModel : null;
            if (!waitForImage) {
                setEnvironmentConsistency({
                    entityId,
                    running: true,
                    text: facingModel
                        ? ''
                        : t('还没有白模，先按开篇生成白模，再核对朝向。', 'No white model yet. Generating one from the opening, then checking facing.'),
                    tone: '',
                });
            }
            const result = await checkEnvironmentImageConsistency(entityId, {
                prompt,
                imageUrl: cropUrl,
                whiteModelUrl: facingModel?.url || '',
                whiteModelScope: facingModel?.scope || '',
                whiteModelPosition: facingModel?.position || '',
            });
            const absorbed = absorbEnvironmentConsistencyResult(entity, result);
            const checkedModel = adoptConsistencyWhiteModel(result) || facingModel;
            const checkedUrl = String(checkedModel?.url || '').trim();
            const editModel = checkedUrl && checkedUrl !== cropUrl ? checkedModel : null;
            if (absorbed.halt) {
                const text = stopConsistencyFlow(entityId, absorbed, { waitForImage });
                if (waitForImage) throw new Error(text);
                return { ok: false, halted: true };
            }
            const instruction = absorbed.imageEditInstruction;
            if (isSpecialCutDerivedEntity(entity)) {
                const redrawPrompt = String(absorbed.nextEntity?.generation_prompt_cn || prompt || '').trim();
                onLog?.(
                    t(
                        `正在用裁出的${plan.grid || plan.position}按特别表述生图：${entityName}`,
                        `Generating ${entityName} from the cropped ${plan.grid || plan.position} with the special camera note.`
                    ),
                    'process'
                );
                if (!waitForImage) {
                    const text = absorbed.summary || t('已对照裁出的宫格做完一致性检查，正在按特别表述生图。', 'Checked the cropped cell. Generating with the special camera note.');
                    setEnvironmentConsistency({ entityId, running: false, text, tone: absorbed.consistent ? 'ok' : 'changed' });
                    showSubjectNotification(text, 'success');
                    await handleGenerate(
                        absorbed.nextEntity,
                        [cropUrl],
                        redrawPrompt,
                        { aspect_ratio: '16:9' },
                        { omitDependencyEntityIds: [plan.mainEntity.id], keepPromptDraft: true }
                    );
                    return { ok: true, mode: 'redraw' };
                }
                const built = buildEntityImageGenerationPrompts(redrawPrompt, redrawPrompt, entity, entities);
                const res = await generateImage(built.prompt, null, [cropUrl], {
                    function_name: 'generate_subjects_i2i',
                    project_id: projectId,
                    episode_id: currentEpisode?.id,
                    entity_id: entity?.id,
                    entity_name: entityName,
                    subject_name: entityName,
                    subject_type: entity?.type,
                    entity_type: entity?.type,
                    prompt_language: resolvedPromptSubmitLang,
                    asset_type: 'subject',
                    aspect_ratio: '16:9',
                    negative_prompt: built.negative_prompt,
                    ...(options?.shouldCancel ? { shouldCancel: options.shouldCancel, parallel_limit_poll_ms: 60_000 } : {}),
                    ...(options?.onJobCreated ? { on_job_created: options.onJobCreated } : {}),
                });
                if (options?.shouldCancel?.()) return { entity, stopped: true };
                const generatedImageUrl = extractImageJobResultUrl(res);
                let resolvedImageUrl = String(generatedImageUrl || '').trim();
                if (!resolvedImageUrl) throw new Error('Generated result missing image URL');
                if (isEphemeralProviderMediaUrl(resolvedImageUrl)) {
                    resolvedImageUrl = await awaitPersistedSubjectEntityImage(entity.id, {
                        initialUrl: resolvedImageUrl,
                        entityName,
                    });
                    if (!resolvedImageUrl) throw new Error('Timed out waiting for durable subject image URL');
                }
                await updateEntity(entity.id, { image_url: resolvedImageUrl });
                return {
                    entity,
                    updatedEnt: { ...absorbed.nextEntity, image_url: resolvedImageUrl },
                    imageUrl: resolvedImageUrl,
                };
            }
            if (!waitForImage) {
                if (instruction) {
                    const editText = withWhiteModelEditInstruction(singleCellEditInstruction(instruction), editModel);
                    const refs = [{ url: cropUrl, type: 'image', weight: 0.8 }];
                    if (editModel) refs.push({ url: checkedUrl, type: 'image', weight: 0.55 });
                    const text = absorbed.summary || t('已按差异生成改图指令，正在局部修改图片。', 'Built an edit instruction from the differences and started a local image edit.');
                    setAdvancedInstruction(editText);
                    setEnvironmentConsistency({ entityId, running: false, text, tone: 'changed' });
                    showSubjectNotification(text, 'success');
                    await handleGenerate(
                        absorbed.nextEntity,
                        refs,
                        editText,
                        { aspect_ratio: '16:9' },
                        { preserveStoredPrompt: true, imageEditOnly: true }
                    );
                    return { ok: true, mode: 'edit' };
                }
                const text = absorbed.consistent
                    ? (absorbed.summary || t('图片与主环境开篇一致，不用改图，正在提质重生。', 'The image matches the opening, so no edit is needed. Enhancing it.'))
                    : `${absorbed.summary || t('图片本身不用改，正在提质重生。', 'The image does not need an edit. Enhancing it.')}${absorbed.targets.length ? `（${absorbed.targets.join('、')}）` : ''}`;
                setEnvironmentConsistency({ entityId, running: false, text, tone: absorbed.consistent ? 'ok' : 'changed' });
                showSubjectNotification(text, 'success');
                await submitAssetQualityRegen(absorbed.nextEntity, { sourceUrl: cropUrl });
                return { ok: true, mode: 'enhance' };
            }
            onLog?.(
                instruction
                    ? t(`一致性检查要求局部修改：${entityName}`, `Consistency check requested a local edit: ${entityName}`)
                    : t(`一致性检查无需修改，正在提质重生：${entityName}`, `Consistency check needs no edit. Enhancing: ${entityName}`),
                'process'
            );
            const currentSize = getEpisodePreferredImageSize(currentEpisode?.episode_info || {});
            const nextSize = instruction ? currentSize : bumpImageSizeOption(currentSize);
            let promptToSend = instruction
                ? withWhiteModelEditInstruction(singleCellEditInstruction(instruction), editModel)
                : ASSET_QUALITY_REGEN_PROMPT;
            let negativePrompt = '';
            if (!instruction) {
                const built = buildEntityImageGenerationPrompts(promptToSend, promptToSend, entity, entities);
                promptToSend = built.prompt;
                negativePrompt = built.negative_prompt;
            }
            const imageRefs = [cropUrl];
            if (instruction && editModel) imageRefs.push(checkedUrl);
            const res = await generateImage(promptToSend, null, imageRefs, {
                function_name: 'generate_subjects_i2i',
                project_id: projectId,
                episode_id: currentEpisode?.id,
                entity_id: entity?.id,
                entity_name: entityName,
                subject_name: entityName,
                subject_type: entity?.type,
                entity_type: entity?.type,
                prompt_language: resolvedPromptSubmitLang,
                asset_type: 'subject',
                aspect_ratio: '16:9',
                negative_prompt: negativePrompt,
                ...(nextSize ? { image_size: nextSize } : {}),
                ...(instruction ? { image_edit_only: true } : {}),
                ...(options?.shouldCancel ? { shouldCancel: options.shouldCancel, parallel_limit_poll_ms: 60_000 } : {}),
                ...(options?.onJobCreated ? { on_job_created: options.onJobCreated } : {}),
            });
            if (options?.shouldCancel?.()) return { entity, stopped: true };
            const generatedImageUrl = extractImageJobResultUrl(res);
            let resolvedImageUrl = String(generatedImageUrl || '').trim();
            if (!resolvedImageUrl) throw new Error('Generated result missing image URL');
            if (isEphemeralProviderMediaUrl(resolvedImageUrl)) {
                onLog?.(
                    t(
                        `衍生环境返回了临时图片地址，正在等待稳定图片入库：${entityName}`,
                        `The derived environment returned a temporary image URL; waiting for a durable image: ${entityName}`
                    ),
                    'process'
                );
                resolvedImageUrl = await awaitPersistedSubjectEntityImage(entity.id, {
                    initialUrl: resolvedImageUrl,
                    entityName,
                });
                if (!resolvedImageUrl) throw new Error('Timed out waiting for durable subject image URL');
            }
            await updateEntity(entity.id, { image_url: resolvedImageUrl });
            return {
                entity,
                updatedEnt: { ...absorbed.nextEntity, image_url: resolvedImageUrl },
                imageUrl: resolvedImageUrl,
            };
        } catch (error) {
            if (waitForImage) throw error;
            const message = consistencyDetailText(error);
            setEnvironmentConsistency({ entityId, running: false, text: message, tone: 'error' });
            showSubjectNotification(message, 'error');
            onLog?.(t(`衍生环境宫格检查失败：${message}`, `Derived grid check failed: ${message}`), 'error');
            return { ok: false };
        } finally {
            if (!waitForImage && isMountedRef.current) setGridRegenPreparing(false);
        }
    };

    const renderEnvironmentConsistencyControls = (entity) => {
        if (!isEnvironmentEntity(entity) || String(entity?.id || '') === 'new') return null;
        const entityId = String(entity?.id || '');
        const hasImage = Boolean(String(entity?.image_url || '').trim());
        const checking = environmentConsistency.running && environmentConsistency.entityId === entityId;
        const busy = checking || isAdvancedLocalModifying || generating;
        const resultNote = environmentConsistency.entityId === entityId ? String(environmentConsistency.text || '') : '';
        const tone = environmentConsistency.entityId === entityId ? environmentConsistency.tone : '';
        const noteClass = tone === 'error'
            ? 'text-red-200'
            : tone === 'changed'
                ? 'text-amber-100'
                : 'text-emerald-100';
        const hint = String(consistencyNotes[entityId] || '');
        return (
            <div className="mb-3 flex w-full flex-col items-start gap-2">
                {resultNote ? <div className={`text-[11px] leading-relaxed ${noteClass}`}>{resultNote}</div> : null}
                <textarea
                    value={hint}
                    onChange={(event) => {
                        const value = event.target.value;
                        setConsistencyNotes((prev) => ({ ...prev, [entityId]: value }));
                    }}
                    disabled={busy}
                    rows={2}
                    placeholder={t(
                        '可空。有特别要改或要提示的点再写，例如：90度格城墙接到城门楼。',
                        'Optional. Add a change or a hint only when you have one, for example: join the wall to the gatehouse in the 90° cell.'
                    )}
                    className="w-full text-xs bg-white/5 border border-white/10 rounded-md px-3 py-2 text-white placeholder-white/30 resize-y outline-none focus:border-primary/50 disabled:cursor-not-allowed disabled:opacity-50"
                />
                <button
                    type="button"
                    onClick={() => { void handleEnvironmentConsistencyCheck(entity); }}
                    disabled={!hasImage || busy}
                    title={hasImage
                        ? t('对照图片和开篇，核对主体个数、件数核销、朝向、位置。没有白模时先生成白模，再对照白模核对主体朝向。有差异时按白模朝向改原图。', 'Compare the image with the opening for subject count, the piece-count ledger, facing, and position. If there is no white model, generate one, then check subject facing against it and edit the original to match.')
                        : t('生成图片后才能检查。', 'Generate an image before checking.')}
                    className="inline-flex items-center gap-2 rounded-md border border-white/15 bg-white/5 px-4 py-2 text-sm font-bold text-white/80 hover:bg-white/10 disabled:cursor-not-allowed disabled:opacity-50"
                >
                    {checking ? <Loader2 className="animate-spin" size={16} /> : <Stethoscope size={16} />}
                    {checking ? t('检查中...', 'Checking...') : t('一致性检查', 'Consistency check')}
                </button>
            </div>
        );
    };

    const handleForceStopSubjectImage = useCallback(async (entityOverride = null) => {
        const targetEntity = entityOverride || selectedEntity;
        const targetEntityId = String(targetEntity?.id || '').trim();
        if (!targetEntityId) return;
        if (stoppingSubjectImageJobs[String(targetEntityId)]) return;

        const currentJob = subjectImageJobs[String(targetEntityId)];
        const jobId = String(currentJob?.jobId || '').trim();
        const entityName = currentJob?.entityName || targetEntity?.name || targetEntity?.name_en || targetEntityId;
        if (currentJob?.jobKind === 'layout' || jobId.startsWith('layout:')) {
            layoutRunRef.current?.controller?.abort();
            clearLocalSubjectImageJobState(targetEntityId);
            if (onLog) onLog(t(`已停止布局：${entityName}`, `Layout stopped: ${entityName}`), 'warning');
            showSubjectNotification(t('已停止布局', 'Layout stopped'), 'warning');
            return;
        }

        setStoppingSubjectImageJobs(prev => ({
            ...(prev || {}),
            [String(targetEntityId)]: true,
        }));

        setGenerating(false);

        if (!jobId) {
            updateSubjectImageJobsAndStorage(prev => {
                const next = { ...(prev || {}) };
                delete next[String(targetEntityId)];
                return next;
            });
            if (onLog) onLog(t(`已清除主体运行状态：${entityName}`, `Cleared subject running state: ${entityName}`), 'warning');
            showSubjectNotification(t('已清除本地主体运行状态', 'Cleared local subject running state'), 'warning');
            setStoppingSubjectImageJobs(prev => {
                const next = { ...(prev || {}) };
                delete next[String(targetEntityId)];
                return next;
            });
            return;
        }

        try {
            const res = await stopGenerationJob('image', jobId, { force: true });
            if (onLog) onLog(res?.message || t(`已请求停止主体任务：${entityName}`, `Stop requested for subject task: ${entityName}`), 'warning');
            showSubjectNotification(t('已请求停止主体任务', 'Subject stop requested'), 'warning');
        } catch (e) {
            const detail = e?.response?.data?.detail || e?.message || 'unknown error';
            const normalizedDetail = String(detail).trim().toLowerCase();
            const missingJob = normalizedDetail.includes('job not found') || normalizedDetail.includes('not found');
            if (!missingJob) {
                if (onLog) onLog(`${t('停止主体任务失败', 'Failed to stop subject task')}: ${detail}`, 'error');
                showSubjectNotification(`${t('停止失败', 'Stop failed')}: ${detail}`, 'error');
                return;
            }
            if (onLog) onLog(t(`后端主体任务不存在，已清除本地状态：${entityName}`, `Backend subject task no longer exists. Cleared local state: ${entityName}`), 'warning');
            showSubjectNotification(t('后端任务不存在，已解除主体锁定', 'Backend job missing, subject lock cleared'), 'warning');
        } finally {
            setStoppingSubjectImageJobs(prev => {
                const next = { ...(prev || {}) };
                delete next[String(targetEntityId)];
                return next;
            });
        }

        updateSubjectImageJobsAndStorage(prev => {
            const next = { ...(prev || {}) };
            delete next[String(targetEntityId)];
            return next;
        });
    }, [onLog, selectedEntity, showSubjectNotification, stopGenerationJob, stoppingSubjectImageJobs, subjectImageJobs, t]);

    const handleRefUpload = async (e) => {
        const file = e.target.files[0];
        if (!file) return;
        setIsUploadingRef(true);
        try {
             // We reuse uploadAsset but don't assign to entity yet, just set as refImage
             const asset = await uploadAsset(file);
             setRefImage(asset);
        } catch (e) {
            console.error(e);
        } finally {
            setIsUploadingRef(false);
            if (e.target) e.target.value = null; // reset input
        }
    };

    const updateEntityImage = async (url, closeModal = true, entityOverride = null, options = {}) => {
        const targetEntity = entityOverride || selectedEntity;
        if (!targetEntity) {
            showSubjectNotification(t('未选中主体，无法复用图片。', 'No subject selected; cannot reuse image.'), 'warning');
            return null;
        }
        if (isSubjectImageActionLocked(targetEntity)) {
            notifySubjectImageActionLocked(targetEntity);
            return null;
        }
        const targetUrl = String(url || '').trim();
        if (!targetUrl) {
            showSubjectNotification(t('没有可用的图片地址。', 'No usable image URL.'), 'warning');
            return null;
        }
        const stableEntityId = String(targetEntity.id || '').trim();
        const isPersistRequiredError = (error) => {
            const detail = String(error?.response?.data?.detail || error?.message || '').toLowerCase();
            return detail.includes('persist') || detail.includes('temporary') || detail.includes('oss');
        };

        const bindImage = async (imageUrl) => {
            const updates = { image_url: imageUrl, ...(options?.extraFields || {}) };
            const saved = await updateEntity(targetEntity.id, updates);
            const persistedUrl = String(saved?.image_url || imageUrl || '').trim();
            const mergedCustomAttributes = saved?.custom_attributes ?? targetEntity?.custom_attributes;
            return {
                ...(targetEntity || {}),
                ...(saved && typeof saved === 'object' ? saved : {}),
                ...updates,
                image_url: persistedUrl,
                custom_attributes: mergedCustomAttributes,
            };
        };

        try {
            let updatedEntity = null;
            try {
                updatedEntity = await bindImage(targetUrl);
            } catch (firstErr) {
                if (!isPersistRequiredError(firstErr)) throw firstErr;
                onLog?.(
                    t(
                        `图片地址需先落库，正在补传后绑定：${targetEntity?.name || stableEntityId}`,
                        `Image URL needs persistence; uploading then binding: ${targetEntity?.name || stableEntityId}`
                    ),
                    'process'
                );
                const persistResult = await persistEntityMedia(Number(stableEntityId), { source_url: targetUrl });
                const durableUrl = String(
                    persistResult?.persisted_url
                    || persistResult?.entity?.image_url
                    || ''
                ).trim();
                if (!durableUrl) throw firstErr;
                // persist-media already wrote image_url; still merge optional anchor fields.
                if (options?.extraFields && Object.keys(options.extraFields).length > 0) {
                    updatedEntity = await bindImage(durableUrl);
                } else {
                    updatedEntity = {
                        ...(targetEntity || {}),
                        ...(persistResult?.entity && typeof persistResult.entity === 'object' ? persistResult.entity : {}),
                        image_url: durableUrl,
                    };
                }
            }

            const finalUrl = String(updatedEntity?.image_url || targetUrl).trim();
            if (!finalUrl) {
                throw new Error(t('绑定后仍未获得可用图片地址', 'No usable image URL after bind'));
            }

            // Force local grid/detail refresh from the server-confirmed URL.
            applySubjectEntityImageLocally(stableEntityId, finalUrl);
            const localPatch = {
                image_url: finalUrl,
                ...(options?.extraFields || {}),
                ...(updatedEntity?.custom_attributes !== undefined
                    ? { custom_attributes: updatedEntity.custom_attributes }
                    : {}),
                ...(updatedEntity?.anchor_description !== undefined
                    ? { anchor_description: updatedEntity.anchor_description }
                    : {}),
            };
            if (selectedEntity && String(selectedEntity.id) === stableEntityId) {
                setSelectedEntity((prev) => ({ ...(prev || {}), ...localPatch }));
            }
            setViewingEntity((prev) => (String(prev?.id || '') === stableEntityId ? { ...prev, ...localPatch } : prev));
            setEntities((prev) => prev.map((ent) => (
                String(ent?.id || '') === stableEntityId ? { ...ent, ...localPatch } : ent
            )));
            setAllEntities((prev) => prev.map((ent) => (
                String(ent?.id || '') === stableEntityId ? { ...ent, ...localPatch } : ent
            )));
            if (closeModal) {
                setShowImageModal(false);
            }

            if (options?.skipAnalyze !== true) {
                persistAnalyzingEntities((prev) => ({
                    ...(prev || {}),
                    [stableEntityId]: { startedAt: Date.now(), initialAnalysisTime: getEntityAnalysisTime(updatedEntity) },
                }));
                try {
                    const analyzedEntity = await analyzeEntityImage(updatedEntity.id, 'script_analysis', null, { background: true });
                    if (analyzedEntity) {
                        persistAnalyzingEntities((prev) => ({
                            ...(prev || {}),
                            [stableEntityId]: { startedAt: Date.now(), initialAnalysisTime: getEntityAnalysisTime(analyzedEntity) },
                        }));
                    }
                } catch (analyzeErr) {
                    console.warn('Background analyze after image bind failed', analyzeErr);
                    onLog?.(
                        t(
                            `图片已绑定，但自动分析启动失败：${targetEntity?.name || stableEntityId}`,
                            `Image bound, but auto-analysis failed to start: ${targetEntity?.name || stableEntityId}`
                        ),
                        'warning'
                    );
                }
            }

            if (options?.notify === true) {
                showSubjectNotification(
                    t(`已绑定图片到「${targetEntity?.name || stableEntityId}」`, `Bound image onto "${targetEntity?.name || stableEntityId}"`),
                    'success'
                );
            }
            return { ...updatedEntity, image_url: finalUrl };
        } catch (e) {
            console.error(e);
            const detail = e?.response?.data?.detail || e?.message || t('未知错误', 'Unknown error');
            showSubjectNotification(`${t('绑定图片失败', 'Failed to bind image')}: ${detail}`, 'error');
            onLog?.(t(`绑定图片失败：${detail}`, `Failed to bind image: ${detail}`), 'error');
            return null;
        }
    };

    const rememberLayoutLine = (entity, lineUrl) => {
        const stableId = String(entity?.id || '').trim();
        const url = String(lineUrl || '').trim();
        if (!stableId || !url) return;
        const patch = (current) => {
            if (String(current?.id || '') !== stableId) return current;
            const attrs = current?.custom_attributes && typeof current.custom_attributes === 'object'
                ? current.custom_attributes
                : {};
            return { ...current, custom_attributes: { ...attrs, layout_line_url: url } };
        };
        setEntities((prev) => (Array.isArray(prev) ? prev.map(patch) : prev));
        setSelectedEntity(patch);
        setViewingEntity(patch);
    };

    const openWhiteModelPreview = (entity) => {
        const ready = whiteModelLineUrl(entity);
        const fallback = whiteModelPaintUrl(entity);
        if (!ready && !fallback) return;
        const label = String(entity?.name || entity?.name_en || '').trim();
        const title = label ? `${label} · ${t('白模', 'White model')}` : t('白模', 'White model');
        const escapeHtml = (value) => String(value || '').replace(/[&<>"']/g, (ch) => (
            { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
        ));
        const winName = `whiteModel_${String(entity?.id || 'preview').replace(/[^\w-]/g, '_')}`;
        const popup = window.open('', winName, 'popup=yes,width=1320,height=820');
        if (!popup) return;
        const writeImage = (url) => {
            const full = getFullUrl(url);
            popup.document.open();
            popup.document.write(
                `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>`
                + '<style>html,body{margin:0;height:100%;background:#111;color:#ddd;font:14px sans-serif}'
                + 'body{display:flex;align-items:center;justify-content:center}'
                + 'img{max-width:100%;max-height:100%;object-fit:contain}</style></head><body>'
                + `<img src="${escapeHtml(full)}" alt="${escapeHtml(title)}"></body></html>`
            );
            popup.document.close();
        };
        if (ready) {
            writeImage(ready);
            popup.focus();
            return;
        }
        popup.document.open();
        popup.document.write(
            `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>`
            + '<style>html,body{margin:0;height:100%;background:#111;color:#ddd;font:14px sans-serif}'
            + 'body{display:flex;align-items:center;justify-content:center}</style></head><body>'
            + `${escapeHtml(t('正在打开生图参考', 'Opening the image reference'))}</body></html>`
        );
        popup.document.close();
        popup.focus();
        ensureEnvironmentLayoutLine(entity?.id).then((res) => {
            const url = String(res?.image_url || '').trim() || fallback;
            const lineUrl = String(res?.custom_attributes?.layout_line_url || '').trim();
            if (lineUrl) rememberLayoutLine(entity, lineUrl);
            if (url) writeImage(url);
        }).catch(() => {
            if (fallback) writeImage(fallback);
        });
    };

    const openLayoutPlatePreview = (entity) => {
        const url = layoutPlateUrl(entity);
        if (!url) return;
        const full = getFullUrl(url);
        const label = String(entity?.name || entity?.name_en || '').trim();
        const title = label ? `${label} · ${t('布局', 'Layout')}` : t('布局', 'Layout');
        const escapeHtml = (value) => String(value || '').replace(/[&<>"']/g, (ch) => (
            { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
        ));
        const winName = `layoutPlate_${String(entity?.id || 'preview').replace(/[^\w-]/g, '_')}`;
        const popup = window.open('', winName, 'popup=yes,width=1320,height=820');
        if (!popup) return;
        popup.document.open();
        popup.document.write(
            `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>`
            + '<style>html,body{margin:0;height:100%;background:#111}body{display:flex;align-items:center;justify-content:center}'
            + 'img{max-width:100%;max-height:100%;object-fit:contain}</style></head><body>'
            + `<img src="${escapeHtml(full)}" alt="${escapeHtml(title)}"></body></html>`
        );
        popup.document.close();
        popup.focus();
    };

    const handleGenerateLayout = async (entity) => {
        const target = entity && entity.id != null ? entity : selectedEntity;
        if (!target?.id || layoutBusyId) return;
        const stableId = String(target.id);
        const entityName = target?.name || target?.name_en || stableId;
        const controller = new AbortController();
        layoutRunRef.current = { id: stableId, controller };
        setLayoutBusyId(stableId);
        updateSubjectImageJobsAndStorage((prev) => ({
            ...(prev || {}),
            [stableId]: {
                jobId: `layout:${stableId}`,
                jobKind: 'layout',
                status: 'running',
                startedAt: Date.now(),
                entityName,
            },
        }));
        onLog?.(t(`开始生成白模：${entityName}，模型编写脚本`, `White model started: ${entityName}, the model writes a script`), 'process');
        try {
            const res = await generateEnvironmentLayout(target.id, { signal: controller.signal });
            if (controller.signal.aborted) return;
            const url = String(res?.custom_attributes?.layout_image_url || res?.image_url || '').trim();
            const plateUrl = String(res?.custom_attributes?.layout_plate_url || '').trim();
            const controlUrl = String(res?.custom_attributes?.layout_control_url || '').trim();
            const lineUrl = String(res?.custom_attributes?.layout_line_url || '').trim();
            if (!url) throw new Error(t('布局没有返回图片', 'Layout returned no image'));
            freshLayoutRef.current[stableId] = {
                layout_image_url: url,
                layout_plate_url: plateUrl,
                layout_control_url: controlUrl,
                layout_line_url: lineUrl,
                previousUrl: whiteModelReferenceUrl(target),
            };
            const returnedAttrs = res?.custom_attributes && typeof res.custom_attributes === 'object'
                ? res.custom_attributes
                : {};
            const localPatch = {
                custom_attributes: {
                    ...returnedAttrs,
                    layout_image_url: url,
                    ...(plateUrl ? { layout_plate_url: plateUrl } : {}),
                },
            };
            if (selectedEntity && String(selectedEntity.id) === stableId) {
                setSelectedEntity((prev) => ({ ...(prev || {}), ...localPatch }));
            }
            setViewingEntity((prev) => (String(prev?.id || '') === stableId ? { ...prev, ...localPatch } : prev));
            setEntities((prev) => prev.map((ent) => (
                String(ent?.id || '') === stableId ? { ...ent, ...localPatch } : ent
            )));
            setAllEntities((prev) => prev.map((ent) => (
                String(ent?.id || '') === stableId ? { ...ent, ...localPatch } : ent
            )));
            const boxCount = Number(res?.box_count || 0) || 0;
            onLog?.(
                t(`白模完成：${entityName}，${boxCount} 具`, `White model finished: ${entityName}, ${boxCount} boxes`),
                'success'
            );
            showSubjectNotification(
                t(
                    '白模已单独保存，当前资产图没有更换。勾选「以白模为参考图」后，四宫格照白模的方向、大小和位置，不照块体形状，颜色按文字。',
                    'The white model is saved on its own. The current asset image is unchanged. When “Use white model as reference” is checked, the four-grid copies facing, size, and position, not the clay block shapes. Color follows the text.'
                ),
                'success'
            );
        } catch (err) {
            if (controller.signal.aborted) return;
            const detail = err?.response?.data?.detail || err?.message || t('未知错误', 'Unknown error');
            onLog?.(t(`白模失败：${entityName}：${detail}`, `White model failed: ${entityName}: ${detail}`), 'error');
            showSubjectNotification(String(detail), 'error');
        } finally {
            if (layoutRunRef.current?.id === stableId) layoutRunRef.current = null;
            clearLocalSubjectImageJobState(stableId);
            setLayoutBusyId('');
        }
    };

    const handleAdjustEnvironmentCamera = async (entity, instruction) => {
        const target = entity && entity.id != null ? entity : viewingEntity;
        const ask = String(instruction || '').trim();
        const stableId = String(target?.id || '');
        const plate = String(target?.image_url || '').trim();
        const derivedCamera = isEnvironmentEntity(target) && !isMainEnvironmentEntity(target);
        if (!stableId || stableId === 'new' || cameraAdjustBusy) return;
        if (!isEnvironmentEntity(target)) {
            showSubjectNotification(t('调整相机只用于环境。', 'Camera adjustment is only for an environment.'), 'warning');
            return;
        }
        if (!owningLayoutEntity(target, allEntities)) {
            showSubjectNotification(
                derivedCamera
                    ? t('还没有布局板。先给所属主环境生成白模。', 'There is no layout plate yet. Generate the white model on the owning main environment first.')
                    : t('还没有布局板。先生成白模。', 'There is no layout plate yet. Generate the white model first.'),
                'warning'
            );
            return;
        }
        if (!ask) {
            showSubjectNotification(t('写下要怎么改相机。', 'Write how the camera should move.'), 'warning');
            return;
        }
        if (!plate) {
            showSubjectNotification(
                derivedCamera
                    ? t('还没有衍生环境图，不能按风格重生。', 'There is no derived environment image yet, so the style cannot be kept.')
                    : t('还没有净板，不能按风格重生。', 'There is no clean plate yet, so the style cannot be kept.'),
                'warning'
            );
            return;
        }
        const entityName = target?.name || target?.name_en || stableId;
        setCameraAdjustBusy(true);
        onLog?.(t(`开始调整相机：${entityName}`, `Adjusting the camera: ${entityName}`), 'process');
        try {
            const res = await adjustEnvironmentCamera(target.id, ask);
            const clayUrl = String(res?.image_url || res?.custom_attributes?.layout_adjust_url || '').trim();
            if (!clayUrl) throw new Error(t('调整白模没有生成。', 'The adjusted white model was not rendered.'));
            const returnedAttrs = res?.custom_attributes && typeof res.custom_attributes === 'object'
                ? res.custom_attributes
                : {};
            const localPatch = {
                custom_attributes: {
                    ...parseEntityCustomAttributes(target),
                    ...returnedAttrs,
                    layout_adjust_url: clayUrl,
                },
            };
            applyEntityLocalPatch(stableId, localPatch);
            const paintPrompt = String(res?.paint_prompt || '').trim() || ask;
            onLog?.(
                derivedCamera
                    ? t(`调整白模已生成，按衍生环境图重生：${entityName}`, `Adjusted white model is ready. Repainting from the derived environment image: ${entityName}`)
                    : t(`调整白模已生成，按净板重生：${entityName}`, `Adjusted white model is ready. Repainting from the clean plate: ${entityName}`),
                'process'
            );
            await handleGenerate(
                { ...target, ...localPatch },
                [
                    { url: plate, type: 'image', weight: 0.85 },
                    { url: clayUrl, type: 'image', weight: 0.7 },
                ],
                paintPrompt,
                { aspect_ratio: '16:9', camera_adjust: true },
                { preserveStoredPrompt: true, imageEditOnly: true }
            );
        } catch (err) {
            const detail = err?.response?.data?.detail || err?.message || t('未知错误', 'Unknown error');
            onLog?.(t(`调整相机失败：${entityName}：${detail}`, `Camera adjustment failed: ${entityName}: ${detail}`), 'error');
            showSubjectNotification(String(detail), 'error');
        } finally {
            setCameraAdjustBusy(false);
        }
    };

    const handleRemoveEntityImage = useCallback(async (entityOverride = null, options = {}) => {
        const targetEntity = entityOverride || selectedEntity;
        const stableEntityId = String(targetEntity?.id || '').trim();
        if (!stableEntityId) return null;
        if (isSubjectImageActionLocked(targetEntity)) {
            notifySubjectImageActionLocked(targetEntity);
            return null;
        }

        const currentImageUrl = String(targetEntity?.image_url || '').trim();
        if (!currentImageUrl) return targetEntity;

        const skipConfirm = Boolean(options?.skipConfirm);
        if (!skipConfirm) {
            const confirmed = await confirmUiMessage(
                t('确认移除该主体当前图片关联？这不会删除素材文件，只会清空主体绑定。', 'Remove the current image association from this subject? The asset file will be kept; only the subject binding will be cleared.')
            );
            if (!confirmed) return null;
        }

        try {
            await updateEntity(Number(stableEntityId), { image_url: null });
            clearSubjectEntityImageLocally(stableEntityId);
            showSubjectNotification(t('已移除主体图片关联', 'Subject image association removed'), 'warning');
            onLog?.(t(`已移除主体图片关联：${targetEntity?.name || targetEntity?.name_en || stableEntityId}`, `Removed subject image association: ${targetEntity?.name || targetEntity?.name_en || stableEntityId}`), 'warning');
            return { ...(targetEntity || {}), image_url: null };
        } catch (e) {
            console.error(e);
            const detail = e?.response?.data?.detail || e?.message || t('未知错误', 'Unknown error');
            showSubjectNotification(`${t('移除图片失败', 'Failed to remove image')}: ${detail}`, 'error');
            return null;
        }
    }, [clearSubjectEntityImageLocally, confirmUiMessage, isSubjectImageActionLocked, onLog, selectedEntity, showSubjectNotification, t]);

    const handleAutoReuseBoundDependencies = async () => {
        if (isAutoReusingAssets) return;
        const scopeLabel = entityEpisodeScope === 'current'
            ? t('当前分集', 'the current episode')
            : t('整个项目', 'the whole project');
        const episodeList = Array.isArray(episodes) ? episodes : [];
        const episodeNumberOf = (episodeId) => {
            const id = String(episodeId || '').trim();
            if (!id) return null;
            const idx = episodeList.findIndex((ep) => String(ep?.id || '').trim() === id);
            if (idx < 0) return null;
            const ep = episodeList[idx];
            if (!ep || ep.is_deleted) return null;
            return resolveEpisodeNumber(ep, idx);
        };
        const urlsShareToken = (leftUrl, rightUrl) => {
            const left = collectAssetUrlTokens(leftUrl);
            const right = collectAssetUrlTokens(rightUrl);
            for (const token of left) {
                if (right.has(token)) return true;
            }
            return false;
        };

        const candidates = [];
        let alreadyReused = 0;
        let lockedCount = 0;
        (scopedEntities || []).forEach((entity) => {
            const source = pickNearestEpisodeSameNameReuseSource(
                entity,
                allEntities,
                episodeNumberOf,
                (candidate) => Boolean(String(candidate?.image_url || '').trim())
            );
            if (!source) return;
            const sourceUrl = String(source?.image_url || '').trim();
            if (!sourceUrl) return;
            const currentUrl = String(entity?.image_url || '').trim();
            if (currentUrl && urlsShareToken(currentUrl, sourceUrl)) {
                alreadyReused += 1;
                return;
            }
            if (isSubjectImageActionLocked(entity)) {
                lockedCount += 1;
                return;
            }
            candidates.push({
                entity,
                source,
                sourceUrl,
                willReplace: Boolean(currentUrl),
            });
        });

        if (!candidates.length) {
            const detailParts = [];
            if (alreadyReused > 0) {
                detailParts.push(t(`${alreadyReused} 个已是最近的上一集同名图`, `${alreadyReused} already use the nearest previous episode's same-name image`));
            }
            if (lockedCount > 0) {
                detailParts.push(t(`${lockedCount} 个图片任务进行中`, `${lockedCount} have a running image job`));
            }
            showSubjectNotification(
                t(
                    `没有可自动复用的主体。需要已有资产依赖，且最近的上一集存在同类型、同名、未删除、并已有图片的主体。${detailParts.length ? `（${detailParts.join('，')}）` : ''}`,
                    `No subjects to auto-reuse. A dependency must match a non-deleted subject of the same type and name in the nearest previous episode that already has an image.${detailParts.length ? ` (${detailParts.join(', ')})` : ''}`
                ),
                'warning'
            );
            return;
        }

        const replaceCount = candidates.filter((item) => item.willReplace).length;
        const emptyCount = candidates.length - replaceCount;
        const extraNotes = [];
        if (alreadyReused > 0) extraNotes.push(t(`已跳过同图 ${alreadyReused} 个`, `skipped ${alreadyReused} already matching`));
        if (lockedCount > 0) extraNotes.push(t(`图片任务中跳过 ${lockedCount} 个`, `skipped ${lockedCount} with a running image job`));
        const confirmed = await confirmUiMessage(t(
            `将把${scopeLabel}内 ${candidates.length} 个已有资产依赖的主体设为复用：采用最近的上一集同类型、同名主体当前的图片。空图 ${emptyCount} 个，覆盖已有图 ${replaceCount} 个。${extraNotes.length ? `${extraNotes.join('，')}。` : ''}是否继续？`,
            `Set ${candidates.length} subjects in ${scopeLabel} that have asset dependencies to reuse the current image of the same-type, same-named subject in the nearest previous episode. ${emptyCount} empty, ${replaceCount} will overwrite an existing image. ${extraNotes.length ? `${extraNotes.join(', ')}. ` : ''}Continue?`
        ));
        if (!confirmed) return;

        setIsAutoReusingAssets(true);
        let successCount = 0;
        let failedCount = 0;
        try {
            for (const item of candidates) {
                const entityName = item.entity?.name || item.entity?.name_en || item.entity?.id;
                const sourceName = item.source?.name || item.source?.name_en || item.source?.id;
                const sourceEpisode = resolveEpisodeDisplayLabelById(item.source?.episode_id);
                const anchor = item.source?.anchor_description;
                const extraFields = (typeof anchor === 'string' && anchor.trim())
                    ? { anchor_description: anchor }
                    : {};
                const updated = await updateEntityImage(item.sourceUrl, false, item.entity, {
                    skipAnalyze: true,
                    notify: false,
                    extraFields,
                });
                if (updated) {
                    successCount += 1;
                    onLog?.(
                        t(
                            `自动复用：${entityName} ← ${sourceEpisode} ${sourceName}`,
                            `Auto reuse: ${entityName} ← ${sourceEpisode} ${sourceName}`
                        ),
                        'success'
                    );
                } else {
                    failedCount += 1;
                }
            }
            showSubjectNotification(
                t(
                    `自动复用完成：成功 ${successCount}，失败 ${failedCount}`,
                    `Auto reuse finished: ${successCount} succeeded, ${failedCount} failed`
                ),
                failedCount > 0 ? 'warning' : 'success'
            );
        } finally {
            setIsAutoReusingAssets(false);
        }
    };

    const matchesBatchGenerateSubjectType = (entity, subjectType) => {
        if (!subjectType) return true;
        if (subjectType === 'environment_main') {
            return isReusableMainEnvironmentAsset(entity);
        }
        const entityType = String(entity?.type || entity?.entity_type || entity?.subject_type || '').trim().toLowerCase();
        if (subjectType === 'character') return entityType === 'character';
        if (subjectType === 'environment') return entityType === 'environment';
        if (subjectType === 'prop') return entityType === 'prop';
        if (subjectType === 'cover_poster' || subjectType === 'poster') {
            return entityType === 'poster' || entityType === 'cover_poster';
        }
        return entityType === String(subjectType).trim().toLowerCase();
    };

    const handleBatchGenerateEntities = async (subjectType = null) => {
        const MIN_BATCH_IMAGE_PROMPT_CHARS = 5;
        const runtimeSnapshot = getSubjectBatchSnapshot();
        if (runtimeSnapshot?.generate?.running && runtimeSnapshot?.generate?.scopeKey === subjectBatchScopeKey) {
            alert(t('批量生图任务正在运行中，请稍候。', 'Batch image generation task is already running.'));
            return;
        }

        const typesZh = {
            character: '角色',
            environment: '环境',
            environment_main: '主环境',
            prop: '道具',
            cover_poster: '海报',
            poster: '海报',
        };
        const typesEn = {
            character: 'characters',
            environment: 'environments',
            environment_main: 'main environments',
            prop: 'props',
            cover_poster: 'posters',
            poster: 'posters',
        };
        const categoryZh = subjectType ? (typesZh[subjectType] || subjectType) : '主体';
        const categoryEn = subjectType ? (typesEn[subjectType] || subjectType) : 'subjects';

        // Respect episode scope selector: "当前分集" only queues this episode's entities.
        const toGenerate = scopedEntities.filter((e) => !e.image_url && matchesBatchGenerateSubjectType(e, subjectType));
        if (toGenerate.length === 0) {
            if (subjectType === 'environment_main') {
                alert(t('当前范围内没有可生图的主环境。', 'No main environments in the current scope need image generation.'));
            } else if (subjectType) {
                alert(t(`当前范围内${categoryZh}均已有图片。`, `All ${categoryEn} in the current scope already have images.`));
            } else {
                alert(t('当前范围内主体均已有图片。', 'All entities in the current scope already have images!'));
            }
            return;
        }

        const scopeZh = entityEpisodeScope === 'current' ? '当前分集中' : '整个项目中';
        const scopeEn = entityEpisodeScope === 'current' ? 'current episode' : 'whole project';
        if (!await confirmUiMessage(
            t(
                `将为${scopeZh} ${toGenerate.length} 个${categoryZh}批量生图。系统按场景→场景内依赖→整体依赖排队，并发不超过账号权限 ${SUBJECT_BATCH_PARALLEL_LIMIT}；依赖未就绪会等待重检，并最多进行 5 轮重排重试。是否继续？`,
                `Batch generate images for ${toGenerate.length} ${categoryEn} in the ${scopeEn}. Queue: scene → within-scene deps → global deps; concurrency capped at account limit ${SUBJECT_BATCH_PARALLEL_LIMIT}. Dependency waiters are re-checked, with up to 5 re-queue rounds. Continue?`
            )
        )) return;

        let scenesToScan = [];
        try {
            if (entityEpisodeScope === 'all') {
                const eps = await fetchEpisodes(projectId).catch(() => []);
                const scenesPromises = eps.map(ep => fetchScenes(ep.id).catch(() => []));
                const allEpsScenes = await Promise.all(scenesPromises);
                scenesToScan = allEpsScenes.flat();
            } else if (currentEpisode?.id) {
                scenesToScan = await fetchScenes(currentEpisode.id).catch(() => []);
            }
        } catch (err) {
            console.warn("Failed to fetch scenes for calculating entity rank", err);
        }

        let sceneRankMap = new Map();
        scenesToScan.forEach((sc, sceneIndex) => {
            const scText = sc.scene_text || '';
            const envName = sc.environment_name || '';
            const chars = sc.linked_characters || '';
            const props = sc.key_props || '';
            const scAll = scText + ' ' + envName + ' ' + chars + ' ' + props;
            
            const refs = extractSceneSubjectRefs(sc) || [];
            const refNames = refs.map(r => String(r.name || '').toLowerCase());

            toGenerate.forEach(e => {
                if (sceneRankMap.has(e.id)) return;
                const eNameLower = String(e.name || '').toLowerCase();
                const eNameEnLower = String(e.name_en || '').toLowerCase();

                const isRefInScene = refNames.includes(eNameLower) || refNames.includes(eNameEnLower);
                const matchName = e.name && scAll.includes(e.name);
                const matchNameEn = e.name_en && scAll.includes(e.name_en);
                if (isRefInScene || matchName || matchNameEn) {
                    sceneRankMap.set(e.id, sceneIndex);
                }
            });
        });

        const nameMap = buildEntityNameMap(allEntities);
        const episodeNumberOf = dependencyEpisodeNumberOf(episodes);
        const orderedToGenerate = sortEntitiesForBatchGeneration(toGenerate, sceneRankMap, allEntities, nameMap, episodeNumberOf);
        const MAX_BATCH_ROUNDS = 5;

        subjectBatchGenerateStopRequestedRef.current = false;
        const batchSessionId = `subject-batch-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
        subjectBatchGenerateSessionRef.current = batchSessionId;
        setIsStoppingBatchGenerateEntities(false);

        updateGenerateBatchRuntimeState(true, { current: 0, total: orderedToGenerate.length, status: 'Initializing...' });
        const batchQueuedAt = Date.now();
        updateSubjectImageJobsAndStorage(prev => {
            const next = { ...(prev || {}) };
            orderedToGenerate.forEach((entity) => {
                const stableEntityId = String(entity?.id || '').trim();
                if (!stableEntityId) return;
                // Do NOT stamp startedAt here: dependency-waiting items must not burn the
                // running-timeout budget. Clock starts only when the job is truly submitted.
                next[stableEntityId] = {
                    ...(next[stableEntityId] || {}),
                    status: 'queued',
                    queuedAt: batchQueuedAt,
                    startedAt: 0,
                    jobId: '',
                    entityName: entity?.name || entity?.name_en || stableEntityId,
                    ...buildSubjectJobMeta(stableEntityId, 'generate', next[stableEntityId]),
                };
            });
            return next;
        });

        // Mutable URL map tracks latest image URLs during the batch (seeded from existing).
        const urlMap = new Map();
        allEntities.forEach(e => {
            if (e.image_url) urlMap.set(e.id, e.image_url);
        });

        const permanentSkipIds = new Set();
        let skippedPromptCount = 0;
        let skippedDepCount = 0;
        let skippedUnresolvedCount = 0;
        let skippedGridRegenCount = 0;
        let failedAttemptCount = 0;
        let completedRounds = 0;

        const entitiesWithLatestImages = () => allEntities.map((item) => {
            const latest = urlMap.get(item.id);
            if (!latest || latest === item.image_url) return item;
            return { ...item, image_url: latest };
        });

        const gridRegenReadiness = (ent) => {
            if (!isGridCropDerivedEntity(ent)) return { state: 'plain' };
            const latestEntities = entitiesWithLatestImages();
            if (derivedImageGenMode === 'regen') {
                const plan = planDerivedGridRegen(ent, latestEntities);
                if (plan?.ok) return { state: 'ready', plan };
                if (plan?.errorCode === 'missing_main_image') {
                    const label = String(plan.mainName || plan.mainEntity?.name || '主环境').trim();
                    return { state: 'waiting', missingLabels: label ? [label] : [] };
                }
                return { state: 'blocked', errorCode: plan?.errorCode || 'unavailable' };
            }
            if (derivedImageGenMode !== 'crop') return { state: 'plain' };
            const plan = planDerivedGridCell(ent, latestEntities);
            if (plan?.ok) return { state: 'crop', plan };
            if (plan?.errorCode === 'missing_main_image') {
                const label = String(plan.mainName || plan.mainEntity?.name || '主环境').trim();
                return { state: 'waiting', missingLabels: label ? [label] : [] };
            }
            return { state: 'blocked', errorCode: plan?.errorCode || 'unavailable' };
        };

        const isReady = (ent) => {
            if (getMissingVisualDependencyTargets(
                ent,
                allEntities,
                (target) => urlMap.get(target.id),
                nameMap,
                episodeNumberOf
            ).length > 0) return false;
            return gridRegenReadiness(ent).state !== 'waiting';
        };

        const countSettled = () => orderedToGenerate.filter(
            (entity) => urlMap.has(entity.id) || permanentSkipIds.has(entity.id)
        ).length;

        try {
            const shouldStopBatchGenerate = () => (
                subjectBatchGenerateSessionRef.current !== batchSessionId
                || subjectBatchGenerateStopRequestedRef.current
            );
            const workerLimit = Math.max(1, SUBJECT_BATCH_PARALLEL_LIMIT);

            const runGenerateEntity = async (entity) => {
                if (shouldStopBatchGenerate()) {
                    return { entity, stopped: true };
                }
                const regenReadiness = gridRegenReadiness(entity);
                if (regenReadiness.state === 'waiting') {
                    return {
                        entity,
                        waitingDependency: true,
                        missingLabels: regenReadiness.missingLabels,
                    };
                }
                if (regenReadiness.state === 'blocked') {
                    return {
                        entity,
                        skippedGridRegen: true,
                        cropPipeline: derivedImageGenMode === 'crop',
                        regenErrorCode: regenReadiness.errorCode,
                    };
                }
                if (regenReadiness.state === 'crop') {
                    let createdJobId = '';
                    try {
                        return await generateDerivedEnvironmentFromCell(entity, {
                            waitForImage: true,
                            plan: regenReadiness.plan,
                            entities: entitiesWithLatestImages(),
                            shouldCancel: shouldStopBatchGenerate,
                            onJobCreated: (jobId) => {
                                const stableJobId = String(jobId || '').trim();
                                if (!stableJobId) return;
                                createdJobId = stableJobId;
                                if (shouldStopBatchGenerate()) {
                                    void stopGenerationJob('image', stableJobId, { force: true });
                                    return;
                                }
                                trackSubjectBatchImageJob('generate', entity, stableJobId);
                            },
                        });
                    } finally {
                        if (createdJobId) {
                            untrackSubjectBatchImageJob('generate', entity?.id);
                        }
                    }
                }
                const epInfo = currentEpisode?.episode_info || {};
                const preferredImageSize = getEpisodePreferredImageSize(epInfo);
                const regenPlan = regenReadiness.state === 'ready' ? regenReadiness.plan : null;
                let promptEntity = entity;
                let basePrompt = promptForDerivedGeneration(
                    entity,
                    getEntityPromptByLang(entity, resolvedPromptSubmitLang)
                ) || entity.description
                    || `A ${entity.type} named ${entity.name}.`;
                if (regenPlan) {
                    const regenEntityId = String(entity?.id || '').trim();
                    const regenDraft = Object.prototype.hasOwnProperty.call(gridRegenPromptDrafts, regenEntityId)
                        ? gridRegenPromptDrafts[regenEntityId]
                        : undefined;
                    basePrompt = resolveSubmittedGridRegenPrompt(entity, regenPlan, regenDraft);
                    promptEntity = {
                        ...entity,
                        negative_prompt_en: DERIVED_GRID_REGEN_NEGATIVE,
                        custom_attributes: {
                            ...parseEntityCustomAttributes(entity),
                            negative_prompt_en: DERIVED_GRID_REGEN_NEGATIVE,
                        },
                    };
                }

                if (!basePrompt || basePrompt.trim().length < 2) {
                    basePrompt = regenPlan ? '' : `${entity.type} ${entity.name}`;
                }
                if (regenPlan && !String(basePrompt || '').trim()) {
                    return { entity, skippedPrompt: true };
                }

                const derivedEnvironment = omitsProjectStyleInjection(entity);
                const styledPrompt = derivedEnvironment
                    ? stripProjectStyleInjection(processPrompt(basePrompt, episodeInfoWithoutProjectStyle(epInfo), allEntities))
                    : prependEntityGlobalStyleToPromptHead(
                        String(processPrompt(basePrompt, epInfo, allEntities) || '').trim(),
                        { injectIfMissing: true }
                    );
                let finalPrompt = (!regenPlan && isMainEnvironmentEntity(entity))
                    ? applyQuadProportionLocks(quadImagePrompt(styledPrompt), entity)
                    : styledPrompt;
                if (finalPrompt.length < MIN_BATCH_IMAGE_PROMPT_CHARS) {
                    return { entity, skippedPrompt: true };
                }

                const missingDependencyTargets = getMissingVisualDependencyTargets(
                    entity,
                    allEntities,
                    (target) => urlMap.get(target.id),
                    nameMap,
                    episodeNumberOf
                );
                if (missingDependencyTargets.length > 0) {
                    return {
                        entity,
                        waitingDependency: true,
                        missingLabels: missingDependencyTargets.map(formatEntityDependencyLabel),
                    };
                }

                const depUrls = [];
                const deps = parseVisualDependencies(entity.visual_dependencies);
                deps.forEach(dep => {
                    if (isDirectImageRefToken(dep)) {
                        depUrls.push(dep);
                        return;
                    }
                    const target = resolveDependencyEntity(
                        dep,
                        allEntities,
                        entity?.episode_id || currentEpisode?.id,
                        episodeNumberOf
                    );

                    if (target && urlMap.has(target.id)) {
                        const refUrl = derivedDependencyImageUrl(
                            entity,
                            { ...target, image_url: urlMap.get(target.id) },
                            entitiesWithLatestImages()
                        );
                        if (refUrl) depUrls.push(refUrl);
                    }
                });
                collectPromoSourceImageUrls(entity, project?.global_info).forEach((url) => depUrls.push(url));
                let uniqueRefs = [...new Set(depUrls)];
                if (usesCroppedCellReference(entity)) {
                    uniqueRefs = await applyCroppedCellReference(entity, entitiesWithLatestImages(), uniqueRefs);
                }
                if (regenPlan) {
                    const mainId = regenPlan.mainEntity?.id;
                    const mainUrl = String((mainId != null && urlMap.get(mainId)) || regenPlan.mainEntity?.image_url || '').trim();
                    uniqueRefs = uniqueRefs.filter((url) => String(url || '').trim() !== mainUrl);
                    onLog?.(
                        t(
                            `批量重生修正：正在裁出${regenPlan.grid}，并按该格提示词生成 ${entity?.name || entity?.name_en || entity?.id}（${regenPlan.mainName}）`,
                            `Batch regen: cropping ${regenPlan.grid} and generating ${entity?.name || entity?.name_en || entity?.id} from that cell prompt (${regenPlan.mainName})`
                        ),
                        'process'
                    );
                    const cropUrl = await ensureMainQuadCellUrl(
                        { ...regenPlan.mainEntity, image_url: mainUrl },
                        regenPlan.position,
                        mainUrl
                    );
                    uniqueRefs = [cropUrl, ...uniqueRefs.filter((url) => url !== cropUrl)];
                }

                if (!regenPlan && whiteModelAsReference && isMainEnvironmentEntity(entity)) {
                    const laidOut = applyWhiteModelQuadReference(finalPrompt, uniqueRefs, entity);
                    finalPrompt = laidOut.prompt;
                    uniqueRefs = laidOut.refs;
                }

                if (onLog) {
                    onLog(
                        `Batch subject refs: entity=${entity?.name || entity?.name_en || entity?.id}, dependency_refs=${depUrls.length}, total_unique=${uniqueRefs.length}${regenPlan ? ', mode=grid_regen' : ''}`,
                        'process'
                    );
                }

                let createdJobId = '';
                try {
                    const { prompt: submissionPrompt, negative_prompt: entityNegativePrompt } = buildEntityImageGenerationPrompts(
                        finalPrompt,
                        basePrompt,
                        promptEntity,
                        allEntities
                    );
                    rememberSubmittedImagePrompt(
                        entity,
                        submissionPrompt,
                        submittedImagePromptKind(entity, submissionPrompt)
                    );
                    const res = await generateImage(submissionPrompt, null, uniqueRefs.length > 0 ? uniqueRefs : null, {
                        function_name: (uniqueRefs && uniqueRefs.length > 0) ? 'generate_subjects_i2i' : 'generate_subjects_t2i',
                        project_id: projectId,
                        episode_id: currentEpisode?.id,
                        entity_id: entity?.id,
                        entity_name: entity?.name || entity?.name_en,
                        subject_name: entity?.name || entity?.name_en,
                        subject_type: entity?.type,
                        entity_type: entity?.type,
                        prompt_language: resolvedPromptSubmitLang,
                        asset_type: 'subject',
                        ...(preferredImageSize ? { image_size: preferredImageSize } : {}),
                        ...((regenPlan || (whiteModelAsReference && whiteModelReferenceUrl(entity))) ? { aspect_ratio: '16:9' } : {}),
                        negative_prompt: entityNegativePrompt,
                        // When account parallel slots are full, poll-wait (1 min) and resubmit;
                        // cancel promptly if the batch is stopped.
                        shouldCancel: shouldStopBatchGenerate,
                        parallel_limit_poll_ms: 60_000,
                        on_job_created: (jobId) => {
                            const stableJobId = String(jobId || '').trim();
                            if (!stableJobId) return;
                            createdJobId = stableJobId;
                            if (shouldStopBatchGenerate()) {
                                void stopGenerationJob('image', stableJobId, { force: true });
                                return;
                            }
                            trackSubjectBatchImageJob('generate', entity, stableJobId);
                        },
                    });

                    if (shouldStopBatchGenerate()) {
                        return { entity, stopped: true };
                    }

                    const generatedImageUrl = extractImageJobResultUrl(res);
                    if (!generatedImageUrl) {
                        throw new Error('Generated result missing image URL');
                    }

                    let resolvedImageUrl = String(generatedImageUrl || '').trim();
                    if (isEphemeralProviderMediaUrl(resolvedImageUrl)) {
                        const tempFilename = getTempMediaFilenameFromUrl(resolvedImageUrl);
                        const tempFileLabel = tempFilename ? `（临时文件：${tempFilename}）` : '';
                        onLog?.(
                            t(
                                `批量主体生图返回了临时图片地址，正在等待稳定图片入库：${entity?.name || entity?.name_en || entity?.id}${tempFileLabel}`,
                                `Batch subject generation returned a temporary image URL; waiting for durable image persistence: ${entity?.name || entity?.name_en || entity?.id}${tempFileLabel}`
                            ),
                            'process'
                        );
                        resolvedImageUrl = await awaitPersistedSubjectEntityImage(entity.id, {
                            initialUrl: resolvedImageUrl,
                            entityName: entity?.name || entity?.name_en || entity?.id,
                        });
                        if (!resolvedImageUrl) {
                            throw new Error('Timed out waiting for durable subject image URL');
                        }
                    }

                    await updateEntity(entity.id, { image_url: resolvedImageUrl });
                    if (isMainEnvironmentEntity(entity)) {
                        try {
                            await persistMainEnvironmentQuadCells({ ...entity, image_url: resolvedImageUrl }, resolvedImageUrl);
                        } catch (cropErr) {
                            const detail = cropErr?.response?.data?.detail || cropErr?.message || t('未知错误', 'Unknown error');
                            onLog?.(
                                t(`主环境四宫裁剪失败：${detail}`, `Failed to crop the main-environment grid: ${detail}`),
                                'warning'
                            );
                        }
                    }
                    return {
                        entity,
                        updatedEnt: { ...entity, image_url: resolvedImageUrl },
                        imageUrl: resolvedImageUrl,
                    };
                } finally {
                    if (createdJobId) {
                        untrackSubjectBatchImageJob('generate', entity?.id);
                    }
                }
            };

            const skipEntityForMissingDependencies = (entity, missingLabels = []) => {
                skippedDepCount += 1;
                permanentSkipIds.add(entity.id);
                clearLocalSubjectImageJobState(entity.id);
                const labelText = (missingLabels || []).filter(Boolean).join('、');
                onLog?.(
                    t(
                        `批量生图跳过：${entity?.name || entity?.name_en || entity?.id}${labelText ? ` 的依赖资产尚未生成图片：${labelText}` : ' 的依赖资产尚未生成图片'}`,
                        `Batch image generation skipped: ${entity?.name || entity?.name_en || entity?.id}${labelText ? ` — dependency assets have no image yet: ${labelText}` : ' — dependency assets have no image yet'}`
                    ),
                    'warning'
                );
            };

            let remainingEntities = [...orderedToGenerate];

            for (let round = 1; round <= MAX_BATCH_ROUNDS && remainingEntities.length > 0; round += 1) {
                if (shouldStopBatchGenerate()) break;

                completedRounds = round;
                const activeTasks = new Map();
                let workQueue = sortEntitiesForBatchGeneration(remainingEntities, sceneRankMap, allEntities, nameMap, episodeNumberOf);
                let waitingQueue = [];
                let currentSceneRank = null;
                let imagesGeneratedThisRound = 0;
                let attemptsThisRound = 0;

                const roundQueuedAt = Date.now();
                updateSubjectImageJobsAndStorage(prev => {
                    const next = { ...(prev || {}) };
                    workQueue.forEach((entity) => {
                        const stableEntityId = String(entity?.id || '').trim();
                        if (!stableEntityId || urlMap.has(entity.id) || permanentSkipIds.has(entity.id)) return;
                        next[stableEntityId] = {
                            ...(next[stableEntityId] || {}),
                            status: 'queued',
                            queuedAt: roundQueuedAt,
                            startedAt: 0,
                            jobId: '',
                            entityName: entity?.name || entity?.name_en || stableEntityId,
                            ...buildSubjectJobMeta(stableEntityId, 'generate', next[stableEntityId]),
                        };
                    });
                    return next;
                });

                onLog?.(
                    t(
                        `批量生图第 ${round}/${MAX_BATCH_ROUNDS} 轮：排队 ${workQueue.length} 项（场景→场景内依赖→整体依赖）`,
                        `Batch image generation round ${round}/${MAX_BATCH_ROUNDS}: queued ${workQueue.length} item(s) (scene → within-scene deps → global deps)`
                    ),
                    'process'
                );

                const getSceneContextLabel = () => {
                    const roundLabel = t(` [第${round}轮]`, ` [Round ${round}]`);
                    if (currentSceneRank == null) return roundLabel;
                    if (currentSceneRank >= 99999) {
                        return `${roundLabel}${t(' (全局/跨场景素材)', ' (Global/Cross-scene assets)')}`;
                    }
                    if (scenesToScan.length > 0) {
                        return `${roundLabel}${t(` (场景 ${currentSceneRank + 1}/${scenesToScan.length})`, ` (Scene ${currentSceneRank + 1}/${scenesToScan.length})`)}`;
                    }
                    return roundLabel;
                };

                const updateGenerateActiveStatus = () => {
                    const settled = countSettled();
                    if (activeTasks.size === 0) {
                        updateGenerateBatchRuntimeState(true, {
                            current: settled,
                            total: orderedToGenerate.length,
                            status: t(
                                `等待依赖重检${getSceneContextLabel()}：待处理 ${workQueue.length + waitingQueue.length}`,
                                `Waiting to re-check dependencies${getSceneContextLabel()}: ${workQueue.length + waitingQueue.length} pending`
                            ),
                        });
                        return;
                    }
                    const activeLabels = Array.from(activeTasks.values())
                        .map(({ entity }) => entity?.name || entity?.name_en || entity?.id)
                        .filter(Boolean)
                        .join(', ');
                    updateGenerateBatchRuntimeState(true, {
                        current: Math.min(settled + 1, orderedToGenerate.length),
                        total: orderedToGenerate.length,
                        status: t(`生成中${getSceneContextLabel()}：${activeLabels}`, `Generating${getSceneContextLabel()}: ${activeLabels}`),
                    });
                };

                const promoteReadyFromWaiting = () => {
                    if (waitingQueue.length === 0) return;
                    const stillWaiting = [];
                    const newlyReady = [];
                    waitingQueue.forEach((entity) => {
                        if (urlMap.has(entity.id) || permanentSkipIds.has(entity.id)) return;
                        if (isReady(entity)) newlyReady.push(entity);
                        else stillWaiting.push(entity);
                    });
                    waitingQueue = stillWaiting;
                    if (newlyReady.length > 0) {
                        workQueue = [...newlyReady, ...workQueue];
                        onLog?.(
                            t(
                                `依赖就绪重检：${newlyReady.length} 项重新进入生图队列`,
                                `Dependency re-check: ${newlyReady.length} item(s) re-queued for generation`
                            ),
                            'process'
                        );
                    }
                };

                const parkUnreadyFromWorkQueue = () => {
                    if (workQueue.length === 0) return;
                    const ready = [];
                    workQueue.forEach((entity) => {
                        if (urlMap.has(entity.id) || permanentSkipIds.has(entity.id)) return;
                        if (isReady(entity)) ready.push(entity);
                        else waitingQueue.push(entity);
                    });
                    workQueue = ready;
                };

                const startNextGenerateTask = () => {
                    promoteReadyFromWaiting();
                    parkUnreadyFromWorkQueue();

                    // Hard cap by user is_active → userBatchParallelLimit; never fan out a whole scene.
                    if (shouldStopBatchGenerate() || activeTasks.size >= workerLimit) {
                        return false;
                    }

                    const nextEntity = workQueue.find((e) => isReady(e));
                    if (!nextEntity) return false;

                    const topRank = sceneRankMap.has(nextEntity.id) ? sceneRankMap.get(nextEntity.id) : 999999;
                    if (topRank !== currentSceneRank) {
                        currentSceneRank = topRank;
                    }

                    workQueue = workQueue.filter((item) => item.id !== nextEntity.id);
                    const entityId = String(nextEntity?.id || '');
                    setLocalSubjectImageJobState(entityId, {
                        status: 'running',
                        startedAt: 0,
                        depsReadyAt: Date.now(),
                        entityName: nextEntity?.name || nextEntity?.name_en || entityId,
                        ...buildSubjectJobMeta(entityId, 'generate'),
                    });
                    const wrappedPromise = runGenerateEntity(nextEntity)
                        .then((value) => ({ entityId, entity: nextEntity, status: 'fulfilled', value }))
                        .catch((reason) => ({ entityId, entity: nextEntity, status: 'rejected', reason }));
                    activeTasks.set(entityId, { entity: nextEntity, promise: wrappedPromise });
                    updateGenerateActiveStatus();
                    return true;
                };

                while (!shouldStopBatchGenerate() && (workQueue.length > 0 || activeTasks.size > 0 || waitingQueue.length > 0)) {
                    while (!shouldStopBatchGenerate() && startNextGenerateTask()) {
                        // Fill available concurrency slots; ready waiters are promoted first.
                    }

                    if (activeTasks.size === 0) {
                        // Nothing runnable this round — keep waiters for the next re-queue round.
                        if (waitingQueue.length > 0 || workQueue.length > 0) {
                            onLog?.(
                                t(
                                    `第 ${round} 轮暂无更多可启动项（等待依赖 ${waitingQueue.length + workQueue.length}），结束本轮。`,
                                    `Round ${round}: no more runnable items (${waitingQueue.length + workQueue.length} waiting on deps); ending round.`
                                ),
                                'process'
                            );
                        }
                        break;
                    }

                    const settledTask = await Promise.race(Array.from(activeTasks.values()).map((item) => item.promise));
                    activeTasks.delete(settledTask.entityId);

                    const entity = settledTask.entity;

                    if (settledTask.status === 'fulfilled') {
                        if (settledTask.value?.stopped) {
                            clearLocalSubjectImageJobState(entity.id);
                        } else if (settledTask.value?.skippedPrompt) {
                            skippedPromptCount += 1;
                            permanentSkipIds.add(entity.id);
                            clearLocalSubjectImageJobState(entity.id);
                            onLog?.(
                                t(
                                    `批量生图跳过：${entity?.name || entity?.name_en || entity?.id} 的提示词少于 ${MIN_BATCH_IMAGE_PROMPT_CHARS} 字符。`,
                                    `Batch image generation skipped: prompt for ${entity?.name || entity?.name_en || entity?.id} is shorter than ${MIN_BATCH_IMAGE_PROMPT_CHARS} chars.`
                                ),
                                'warning'
                            );
                        } else if (settledTask.value?.skippedGridRegen) {
                            skippedGridRegenCount += 1;
                            permanentSkipIds.add(entity.id);
                            clearLocalSubjectImageJobState(entity.id);
                            onLog?.(
                                t(
                                    `批量生图跳过：${entity?.name || entity?.name_en || entity?.id} ${settledTask.value?.cropPipeline ? '无法按宫格裁剪' : '无法重生修正'}。${derivedGridRegenErrorText(settledTask.value?.regenErrorCode)}`,
                                    `Batch image generation skipped: ${entity?.name || entity?.name_en || entity?.id} ${settledTask.value?.cropPipeline ? 'has no saved grid cell' : 'cannot use grid regen'}. ${derivedGridRegenErrorText(settledTask.value?.regenErrorCode)}`
                                ),
                                'warning'
                            );
                        } else if (settledTask.value?.waitingDependency) {
                            // Race: deps vanished after dequeue — park and re-check later (do not permanent-skip).
                            waitingQueue.push(entity);
                            setLocalSubjectImageJobState(String(entity.id || ''), {
                                status: 'queued',
                                startedAt: 0,
                                entityName: entity?.name || entity?.name_en || entity?.id,
                                ...buildSubjectJobMeta(String(entity.id || ''), 'generate'),
                            });
                            onLog?.(
                                t(
                                    `批量生图暂缓：${entity?.name || entity?.name_en || entity?.id} 依赖尚未就绪，等待重检` +
                                        `${(settledTask.value?.missingLabels || []).length ? `（${settledTask.value.missingLabels.join('、')}）` : ''}`,
                                    `Batch generation deferred: ${entity?.name || entity?.name_en || entity?.id} waiting on dependencies` +
                                        `${(settledTask.value?.missingLabels || []).length ? ` (${settledTask.value.missingLabels.join(', ')})` : ''}; will re-check`
                                ),
                                'process'
                            );
                        } else if (settledTask.value?.imageUrl) {
                            urlMap.set(entity.id, settledTask.value.imageUrl);
                            applySubjectEntityImageLocally(entity.id, settledTask.value.imageUrl);
                            clearLocalSubjectImageJobState(entity.id);
                            imagesGeneratedThisRound += 1;
                            attemptsThisRound += 1;
                            // Other tasks finishing unlocks dependents — promote immediately.
                            promoteReadyFromWaiting();
                        }
                    } else if (subjectBatchGenerateSessionRef.current === batchSessionId) {
                        const failReason = settledTask.reason;
                        const failDetail = String(
                            failReason?.response?.data?.detail || failReason?.message || ''
                        );
                        const failStatus = Number(failReason?.response?.status || 0);
                        const isParallelLimitWaitCancel = failReason?.code === 'PARALLEL_LIMIT_WAIT_CANCELLED'
                            || /cancelled while waiting for parallel slot/i.test(failDetail);
                        const isParallelLimitError = failStatus === 429
                            && /并行|parallel|上限|is_active|请等待进行中的任务完成/i.test(failDetail);

                        if (isParallelLimitWaitCancel || shouldStopBatchGenerate()) {
                            clearLocalSubjectImageJobState(entity.id);
                        } else if (isParallelLimitError) {
                            // Safety net if submit-level wait exhausted: re-queue and wait for a free slot.
                            workQueue.unshift(entity);
                            setLocalSubjectImageJobState(String(entity.id || ''), {
                                status: 'queued',
                                startedAt: 0,
                                entityName: entity?.name || entity?.name_en || entity?.id,
                                ...buildSubjectJobMeta(String(entity.id || ''), 'generate'),
                            });
                            onLog?.(
                                t(
                                    `并发已满，等待进行中的图片完成腾出空缺后再提交：${entity?.name || entity?.name_en || entity?.id}`,
                                    `Parallel limit reached; waiting for in-flight images to free a slot before resubmitting: ${entity?.name || entity?.name_en || entity?.id}`
                                ),
                                'process'
                            );
                            if (activeTasks.size === 0) {
                                updateGenerateBatchRuntimeState(true, {
                                    current: countSettled(),
                                    total: orderedToGenerate.length,
                                    status: t(
                                        `等待并发空缺中${getSceneContextLabel()}（约 1 分钟后重试）`,
                                        `Waiting for a free parallel slot${getSceneContextLabel()} (retry in ~1 min)`
                                    ),
                                });
                                await new Promise((resolve) => setTimeout(resolve, 60_000));
                            }
                        } else {
                            attemptsThisRound += 1;
                            failedAttemptCount += 1;
                            console.error(`Batch Gen Error for ${entity.name}`, failReason);
                            onLog?.(
                                t(
                                    `批量生图失败：${entity?.name || entity?.name_en || entity?.id} - ${failDetail || 'Unknown error'}`,
                                    `Batch image generation failed: ${entity?.name || entity?.name_en || entity?.id} - ${failDetail || 'Unknown error'}`
                                ),
                                'error'
                            );
                            updateSubjectImageJobsAndStorage(prev => {
                                const stableEntityId = String(entity?.id || '').trim();
                                const existing = prev?.[stableEntityId];
                                if (!stableEntityId || !existing || String(existing?.jobId || '').trim()) {
                                    return prev;
                                }
                                const next = { ...(prev || {}) };
                                delete next[stableEntityId];
                                return next;
                            });
                            // Keep in remaining for a later round retry.
                            setLocalSubjectImageJobState(String(entity.id || ''), {
                                status: 'queued',
                                startedAt: 0,
                                entityName: entity?.name || entity?.name_en || entity?.id,
                                ...buildSubjectJobMeta(String(entity.id || ''), 'generate'),
                            });
                        }
                    }

                    updateGenerateBatchRuntimeState(true, {
                        current: countSettled(),
                        total: orderedToGenerate.length,
                        status: t(
                            `已处理 ${countSettled()}/${orderedToGenerate.length}${getSceneContextLabel()}`,
                            `Processed ${countSettled()}/${orderedToGenerate.length}${getSceneContextLabel()}`
                        ),
                    });
                    updateGenerateActiveStatus();
                }

                remainingEntities = remainingEntities.filter(
                    (entity) => !urlMap.has(entity.id) && !permanentSkipIds.has(entity.id)
                );

                if (shouldStopBatchGenerate()) break;
                if (remainingEntities.length === 0) break;

                // No runnable work and no new images → further rounds cannot unlock external/circular deps.
                if (imagesGeneratedThisRound === 0 && attemptsThisRound === 0) {
                    onLog?.(
                        t(
                            `第 ${round} 轮无进展（均被依赖阻塞），停止后续重排。`,
                            `Round ${round} made no progress (all blocked by dependencies); stopping further re-queues.`
                        ),
                        'warning'
                    );
                    break;
                }

                if (round < MAX_BATCH_ROUNDS && remainingEntities.length > 0) {
                    onLog?.(
                        t(
                            `第 ${round} 轮完成：本轮成功 ${imagesGeneratedThisRound}，仍有 ${remainingEntities.length} 项未生成，启动第 ${round + 1} 轮重排。`,
                            `Round ${round} done: ${imagesGeneratedThisRound} succeeded, ${remainingEntities.length} still missing images; starting round ${round + 1} re-queue.`
                        ),
                        'process'
                    );
                }
            }

            // Final pass: permanently skip anything still without an image.
            if (!shouldStopBatchGenerate()) {
                remainingEntities.forEach((entity) => {
                    if (urlMap.has(entity.id) || permanentSkipIds.has(entity.id)) return;
                    const missingDependencyTargets = getMissingVisualDependencyTargets(
                        entity,
                        allEntities,
                        (target) => urlMap.get(target.id),
                        nameMap,
                        episodeNumberOf
                    );
                    if (missingDependencyTargets.length > 0) {
                        skipEntityForMissingDependencies(
                            entity,
                            missingDependencyTargets.map(formatEntityDependencyLabel)
                        );
                        return;
                    }
                    const regenReadiness = gridRegenReadiness(entity);
                    if (regenReadiness.state === 'waiting') {
                        skipEntityForMissingDependencies(entity, regenReadiness.missingLabels);
                        return;
                    }
                    if (regenReadiness.state === 'blocked') {
                        skippedGridRegenCount += 1;
                        permanentSkipIds.add(entity.id);
                        clearLocalSubjectImageJobState(entity.id);
                        onLog?.(
                            t(
                                `批量生图跳过：${entity?.name || entity?.name_en || entity?.id} ${derivedImageGenMode === 'crop' ? '无法按宫格裁剪' : '无法重生修正'}。${derivedGridRegenErrorText(regenReadiness.errorCode)}`,
                                `Batch image generation skipped: ${entity?.name || entity?.name_en || entity?.id} ${derivedImageGenMode === 'crop' ? 'has no saved grid cell' : 'cannot use grid regen'}. ${derivedGridRegenErrorText(regenReadiness.errorCode)}`
                            ),
                            'warning'
                        );
                        return;
                    }
                    // Ready but still no image after all rounds (typically repeated generation failures).
                    skippedUnresolvedCount += 1;
                    permanentSkipIds.add(entity.id);
                    clearLocalSubjectImageJobState(entity.id);
                    onLog?.(
                        t(
                            `批量生图跳过：${entity?.name || entity?.name_en || entity?.id} 经 ${completedRounds} 轮重排后仍未生成图片`,
                            `Batch image generation skipped: ${entity?.name || entity?.name_en || entity?.id} still has no image after ${completedRounds} re-queue round(s)`
                        ),
                        'warning'
                    );
                });
            }

            if (subjectBatchGenerateSessionRef.current !== batchSessionId || subjectBatchGenerateStopRequestedRef.current) {
                alert(t('批量生图已停止。', 'Batch image generation stopped.'));
            } else if (skippedDepCount > 0 || skippedPromptCount > 0 || skippedUnresolvedCount > 0 || skippedGridRegenCount > 0 || failedAttemptCount > 0) {
                const summaryParts = [];
                if (completedRounds > 1) {
                    summaryParts.push(
                        t(`共 ${completedRounds} 轮重排`, `${completedRounds} re-queue round(s)`)
                    );
                }
                if (skippedDepCount > 0) {
                    summaryParts.push(
                        t(`跳过 ${skippedDepCount} 个依赖未就绪项`, `skipped ${skippedDepCount} item(s) with missing dependency images`)
                    );
                }
                if (skippedUnresolvedCount > 0) {
                    summaryParts.push(
                        t(`跳过 ${skippedUnresolvedCount} 个多轮仍未完成项`, `skipped ${skippedUnresolvedCount} item(s) still unfinished after re-queue rounds`)
                    );
                }
                if (skippedPromptCount > 0) {
                    summaryParts.push(
                        t(`跳过 ${skippedPromptCount} 个提示词过短项`, `skipped ${skippedPromptCount} item(s) with short prompts`)
                    );
                }
                if (skippedGridRegenCount > 0) {
                    summaryParts.push(
                        t(`跳过 ${skippedGridRegenCount} 个无法按宫格处理的项`, `skipped ${skippedGridRegenCount} item(s) that could not use a grid cell`)
                    );
                }
                if (failedAttemptCount > 0) {
                    summaryParts.push(
                        t(`失败尝试 ${failedAttemptCount} 次`, `${failedAttemptCount} failed attempt(s)`)
                    );
                }
                alert(
                    t(
                        `批量生图完成。${summaryParts.join('，')}。详情请查看日志。`,
                        `Batch generation complete. ${summaryParts.join(', ')}. See logs for details.`
                    )
                );
            } else {
                alert(
                    completedRounds > 1
                        ? t(`批量生图完成（共 ${completedRounds} 轮重排）。`, `Batch generation complete (${completedRounds} re-queue rounds).`)
                        : t('批量生图完成。', 'Batch generation complete.')
                );
            }
        } catch (e) {
            console.error(e);
            alert("Batch Generation Failed: " + e.message);
        } finally {
            if (subjectBatchGenerateSessionRef.current === batchSessionId) {
                subjectBatchGenerateSessionRef.current = '';
            }
            subjectBatchGenerateActiveJobsRef.current.clear();
            updateSubjectImageJobsAndStorage(prev => {
                const next = { ...(prev || {}) };
                orderedToGenerate.forEach((entity) => {
                    const stableEntityId = String(entity?.id || '').trim();
                    if (!stableEntityId) return;
                    const existing = next[stableEntityId];
                    if (!existing) return;
                    if (String(existing?.jobKind || 'generate').trim() !== 'generate') return;
                    delete next[stableEntityId];
                });
                return next;
            });
            setStoppingSubjectImageJobs(prev => {
                const next = { ...(prev || {}) };
                orderedToGenerate.forEach((entity) => {
                    const stableEntityId = String(entity?.id || '').trim();
                    if (!stableEntityId) return;
                    delete next[stableEntityId];
                });
                return next;
            });
            clearPendingSubjectBatchImagePlaceholders();
            updateGenerateBatchRuntimeState(false, null);
            subjectBatchGenerateStopRequestedRef.current = false;
            setIsStoppingBatchGenerateEntities(false);
        }
    };

    const handleStopSubjectBatchTasks = async () => {
        const hasRunningTask = isBatchGeneratingEntities || isBatchAnalyzingEntities || isBatchReconstructingEntities;
        if (!hasRunningTask) return;

        setIsStoppingBatchGenerateEntities(true);
        subjectImageJobPollTokenRef.current += 1;
        let forcedStoppedJobCount = 0;

        if (isBatchGeneratingEntities) {
            subjectBatchGenerateStopRequestedRef.current = true;
            subjectBatchGenerateSessionRef.current = '';
            forcedStoppedJobCount += await forceStopTrackedSubjectBatchImageJobs('generate');
            updateGenerateBatchRuntimeState(false, null);
        }

        if (isBatchAnalyzingEntities) {
            subjectBatchAnalyzeStopRequestedRef.current = true;
            subjectBatchAnalyzeSessionRef.current = '';
            updateAnalyzeBatchRuntimeState(false, null);
        }

        if (isBatchReconstructingEntities) {
            subjectBatchReconstructStopRequestedRef.current = true;
            subjectBatchReconstructSessionRef.current = '';
            forcedStoppedJobCount += await forceStopTrackedSubjectBatchImageJobs('reconstruct');
            updateReconstructBatchRuntimeState(false, null);
        }

        clearPendingSubjectBatchImagePlaceholders();

        setIsStoppingBatchGenerateEntities(false);
        if (onLog) onLog(t('已请求停止当前批量任务。', 'Stop requested for current batch task.'), 'warning');
        showSubjectNotification(
            forcedStoppedJobCount > 0
                ? t(`已请求停止当前批量任务，并强制停止 ${forcedStoppedJobCount} 个已提交图片任务。`, `Stop requested for current batch task. Force-stopped ${forcedStoppedJobCount} submitted image jobs.`)
                : t('已请求停止当前批量任务。未提交的后续任务将不再继续。', 'Stop requested for current batch task. Pending unsubmitted tasks will not continue.'),
            'warning'
        );
    };

    const hasRunningSubjectBatchTask = isBatchGeneratingEntities || isBatchAnalyzingEntities || isBatchReconstructingEntities;

    const openAiDiagnosisModal = useCallback(() => {
        const episodeLabel = buildEpisodeDisplayLabel({
            episodeNumber: currentEpisode?.episode_number,
            title: currentEpisode?.title,
        });
        const stats = subjectCategoryStats || {};
        const typeLine = (key, label) => {
            const row = stats[key] || { total: 0, generated: 0 };
            return `${label}=已生图${row.generated || 0}/合计${row.total || 0}`;
        };
        const missingImages = (scopedEntities || [])
            .filter((entity) => !String(entity?.image_url || '').trim())
            .slice(0, 20)
            .map((entity) => `${entity?.type || '-'}:${entity?.name || entity?.id || '-'}`)
            .join('；');
        const missingDeps = (scopedEntities || [])
            .map((entity) => {
                const deps = parseVisualDependencies(entity?.visual_dependencies || entity?.visualDependencies || '');
                if (!deps.length) return null;
                const unresolved = deps.filter((depName) => {
                    const key = normalizeSubjectKey(depName);
                    if (!key) return false;
                    const match = resolveDependencyEntity(depName, allEntities, entity?.episode_id || currentEpisode?.id, dependencyEpisodeNumberOf(episodes));
                    return !match || !String(match?.image_url || '').trim();
                });
                if (!unresolved.length) return null;
                return `${entity?.name || entity?.id || '-'}: 缺依赖图 ${unresolved.join('、')}`;
            })
            .filter(Boolean)
            .slice(0, 15)
            .join('；');
        const batchParts = [];
        if (isBatchGeneratingEntities) {
            batchParts.push(
                `批量生图中 ${batchEntityProgress ? `${batchEntityProgress.current}/${batchEntityProgress.total}` : ''} ${batchEntityProgress?.status || ''}`.trim()
            );
        }
        if (isBatchAnalyzingEntities) {
            batchParts.push(
                `批量反推中 ${batchAnalyzeProgress ? `${batchAnalyzeProgress.current}/${batchAnalyzeProgress.total}` : ''}`.trim()
            );
        }
        if (isBatchReconstructingEntities) {
            batchParts.push(
                `批量参考生图中 ${batchReconstructProgress ? `${batchReconstructProgress.current}/${batchReconstructProgress.total}` : ''}`.trim()
            );
        }
        const summary = [
            `项目：${project?.title || projectId || '-'}`,
            `分集：${episodeLabel || '-'} (id=${currentEpisode?.id || '-'})`,
            `查看范围：${entityEpisodeScope === 'current' ? '当前分集' : '整个项目'}`,
            `当前页签：${subTab || '-'}`,
            `资产统计：合计已生图${(scopedEntities || []).filter((e) => e?.image_url).length}/${(scopedEntities || []).length}；${typeLine('character', '角色')}；${typeLine('environment', '环境')}；${typeLine('prop', '道具')}；${typeLine('poster', '海报')}`,
            `批量任务：${batchParts.length ? batchParts.join(' | ') : '无'}`,
            `未生图资产（最多20）：${missingImages || '（无）'}`,
            `依赖未齐套（最多15）：${missingDeps || '（无）'}`,
        ].join('\n');
        setAiDiagnosisWorkspaceSummary(summary);
        setAiDiagnosisOpen(true);
    }, [
        allEntities,
        batchAnalyzeProgress,
        batchEntityProgress,
        batchReconstructProgress,
        currentEpisode?.episode_number,
        currentEpisode?.id,
        currentEpisode?.title,
        entityEpisodeScope,
        isBatchAnalyzingEntities,
        isBatchGeneratingEntities,
        isBatchReconstructingEntities,
        project?.title,
        projectId,
        scopedEntities,
        subTab,
        subjectCategoryStats,
    ]);

    useEffect(() => {
        const recentUrlSet = new Set(
            Object.values(recentlyCompletedSubjectImageUrlsRef.current || {})
                .map((entry) => String(entry?.imageUrl || '').trim())
                .filter(Boolean)
        );
        const preloadTargets = (Array.isArray(entities) ? entities : [])
            .map((item) => String(item?.image_url || '').trim())
            .filter(Boolean)
            // Skip freshly completed URLs — they can 404 briefly while OSS propagates;
            // SafeImage already retries those with retryOnError.
            .filter((url) => !recentUrlSet.has(url))
            .slice(0, 18);

        if (!preloadTargets.length) return;

        const timers = [];
        preloadTargets.forEach((url, idx) => {
            if (isWarmMediaUrl(url) || isBrokenMediaUrl(url)) return;
            const timer = setTimeout(() => {
                try {
                    const img = new window.Image();
                    img.decoding = 'async';
                    img.src = getFullUrl(url);
                    img.onload = () => rememberWarmMediaUrl(url);
                    // Never poison the shared broken-URL cache from speculative preload.
                    // A single early 404 here used to mark the URL broken globally, so grid
                    // SafeImage instances initialized as failed until a manual Reload Media.
                    img.onerror = () => {};
                } catch {
                    // Ignore preload failures and let normal rendering continue.
                }
            }, idx * 70);
            timers.push(timer);
        });

        return () => {
            timers.forEach((timer) => clearTimeout(timer));
        };
    }, [entities, subTab]);

    const handleGenerateEntityFromText = async (entityName, textDesc) => {
        try {
            setIsGeneratingRow(true);
            const created = await generateEntityFromText(projectId, entityName, textDesc, null, currentEpisode?.id || null);
            const createdType = String(created?.type || '').trim().toLowerCase();
            if (createdType && ['character', 'environment', 'prop', 'poster'].includes(createdType)) {
                setSubTab(createdType);
            }
            await loadEntities();
            setShowAiEntityCreateModal(false);
        } catch (e) {
            console.error(e);
            alert("生成失败: " + String(e));
        } finally {
            setIsGeneratingRow(false);
        }
    };

    const handleGenerateEntityFromImage = async (entityName, imageFile) => {
        try {
            setIsGeneratingRow(true);
            const created = await generateEntityFromImage(projectId, entityName, imageFile, null, currentEpisode?.id || null);
            const createdType = String(created?.type || '').trim().toLowerCase();
            if (createdType && ['character', 'environment', 'prop', 'poster'].includes(createdType)) {
                setSubTab(createdType);
            }
            await loadEntities();
            setShowAiEntityCreateModal(false);
        } catch (e) {
            console.error(e);
            alert("生成失败: " + String(e));
        } finally {
            setIsGeneratingRow(false);
        }
    };

    const handleGenerateDerivedEntity = async (entityName, baseEntityId, textDesc) => {
        try {
            setIsGeneratingRow(true);
            const created = await generateEntityDerived(projectId, entityName, baseEntityId, textDesc, null, currentEpisode?.id || null);
            const createdType = String(created?.type || '').trim().toLowerCase();
            if (createdType && ['character', 'environment', 'prop', 'poster'].includes(createdType)) {
                setSubTab(createdType);
            }
            await loadEntities();
            setShowAiEntityCreateModal(false);
        } catch (e) {
            console.error(e);
            alert("生成失败: " + String(e));
        } finally {
            setIsGeneratingRow(false);
        }
    };

    return (
        <div className="p-6 h-full flex flex-col w-full relative">
            <input
                ref={materialSourceFileInputRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={handleMaterialSourceFileSelected}
            />
            <MarkdownHelpModal
                open={manualModalOpen}
                initialDocKey="assets"
                onClose={() => setManualModalOpen(false)}
                uiLang={uiLang}
            />
            <AiDiagnosisModal
                open={aiDiagnosisOpen}
                onClose={() => setAiDiagnosisOpen(false)}
                uiLang={uiLang}
                pageKey="assets"
                systemLogs={systemPanelLogs}
                workspaceSummary={aiDiagnosisWorkspaceSummary}
                projectId={projectId}
                episodeId={currentEpisode?.id}
                episodeLabel={buildEpisodeDisplayLabel({
                    episodeNumber: currentEpisode?.episode_number,
                    title: currentEpisode?.title,
                })}
                systemApiId={selectedScriptAnalysisApiId}
                onLog={onLog}
            />
            {subjectNotification && (
                <div className={`absolute top-4 right-4 z-50 px-4 py-3 rounded-lg shadow-2xl border text-sm max-w-md ${subjectNotification.type === 'error' ? 'bg-red-500/90 border-red-300/40 text-white' : subjectNotification.type === 'warning' ? 'bg-amber-500/90 border-amber-300/40 text-black' : subjectNotification.type === 'info' ? 'bg-sky-500/90 border-sky-300/40 text-white' : 'bg-emerald-500/90 border-emerald-300/40 text-white'}`}>
                    {subjectNotification.message}
                </div>
            )}
            <div className="flex justify-between items-start mb-6 gap-4">
                <div className="flex flex-col gap-3">
                    <div className="flex gap-1.5 bg-gradient-to-r from-white/10 via-white/5 to-white/10 border border-white/15 p-1.5 rounded-xl self-start shadow-[0_0_0_1px_rgba(255,255,255,0.05)]">
                        <span className="inline-flex items-center rounded-full border border-primary/30 bg-primary/10 px-2.5 py-1 text-xs font-bold text-primary font-mono mr-1">
                            {t('合计', 'Total')}: {scopedEntities.filter(e => e.image_url).length}/{scopedEntities.length}
                        </span>
                        {[
                            { key: 'character', label: t('角色', 'Char'), title: t('角色', 'Characters') },
                            { key: 'environment', label: t('环境', 'Env'), title: t('环境', 'Environments') },
                            { key: 'prop', label: t('道具', 'Prop'), title: t('道具', 'Props') },
                            { key: 'poster', label: t('海报', 'Poster'), title: t('封面海报', 'Cover Poster') },
                        ].map(({ key, label, title }) => {
                            const stat = subjectCategoryStats[key] || { total: 0, generated: 0 };
                            return (
                            <button
                                key={key}
                                onClick={() => setSubTab(key)}
                                className={`px-5 py-2.5 text-xs font-extrabold uppercase rounded-lg transition-all border ${subTab === key ? "bg-primary text-black border-primary shadow-[0_0_16px_rgba(255,210,64,0.35)]" : "bg-black/20 border-white/10 hover:bg-white/10 text-muted-foreground hover:text-white"}`}
                                title={title}
                            >
                                {label} ({stat.generated}/{stat.total})
                            </button>
                        )})}
                        <div className="flex items-center ml-2 border-l border-white/20 pl-2 gap-2">
                            <FunctionApiSelector functionName="generate_subjects_t2i" configs={functionApiConfigs} label={t("文生图: ", "T2I: ")} />
                            <FunctionApiSelector functionName="generate_subjects_i2i" configs={functionApiConfigs} label={t("图生图: ", "I2I: ")} />
                            <FunctionApiSelector functionName="script_analysis" configs={functionApiConfigs} label={t("分析: ", "Analysis: ")} />
                        </div>
                        <div className="flex items-center ml-2 border-l border-white/20 pl-2 gap-2">
                            <select
                                value={entityEpisodeScope}
                                onChange={(e) => setEntityEpisodeScope(e.target.value)}
                                className="rounded-lg border border-white/10 bg-black/20 px-3 py-2 text-xs font-bold text-white outline-none transition-colors hover:bg-white/10"
                            >
                                <option value="current">{t('当前分集', 'Current Episode')}</option>
                                <option value="all">{t('整个项目', 'Whole Project')}</option>
                            </select>
                        </div>
                        <div className="flex items-center ml-2 border-l border-white/20 pl-2 gap-2">
                            <button
                                type="button"
                                onClick={() => setManualModalOpen(true)}
                                className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-white/80 transition-colors hover:bg-white/10 hover:text-white"
                                title={t('查看资产页面操作手册', 'View assets manual')}
                                aria-label={t('资产页面操作手册', 'Assets Manual')}
                            >
                                <Info className="w-4 h-4" />
                            </button>
                            <button
                                type="button"
                                onClick={openAiDiagnosisModal}
                                className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-emerald-400/30 bg-emerald-500/10 text-emerald-200 transition-colors hover:bg-emerald-500/20 hover:text-emerald-100"
                                title={t('AI 诊断（Agent）：多轮对话，结合手册、日志与资产工作区给出建议', 'AI Diagnosis (Agent): multi-turn chat with manual, logs, and assets workspace')}
                                aria-label={t('AI 诊断', 'AI Diagnosis')}
                            >
                                <Stethoscope className="w-4 h-4" />
                            </button>
                            <div className="relative group/batchgen">
                             <button 
                                onClick={() => handleBatchGenerateEntities(null)}
                                disabled={isBatchGeneratingEntities || isBatchReconstructingEntities}
                                className="bg-[#111114] border border-white/10 rounded px-2 py-1 text-xs text-white outline-none hover:border-primary/50 disabled:opacity-50 transition-colors whitespace-nowrap relative pr-6"
                                title={t(
                                    entityEpisodeScope === 'current'
                                        ? '批量生成当前分集实体（可分类；场景/依赖排队，最多5轮重排）'
                                        : '批量生成整个项目实体（可分类；场景/依赖排队，最多5轮重排）',
                                    entityEpisodeScope === 'current'
                                        ? 'Batch generate current-episode entities (by category; scene/dependency queue, up to 5 re-queue rounds)'
                                        : 'Batch generate whole-project entities (by category; scene/dependency queue, up to 5 re-queue rounds)'
                                )}
                            >
                                 {isBatchGeneratingEntities ? (
                                     <span className="whitespace-nowrap">{t('批处理中', 'Batching')} {batchEntityProgress ? `${batchEntityProgress.current}/${batchEntityProgress.total}` : '...'}</span>
                                 ) : (
                                     <span className="whitespace-nowrap">{t('批量生图', 'Batch Generate Images')}</span>
                                 )}
                                 <ChevronDown size={14} className="absolute right-1 top-1/2 -translate-y-1/2 text-white/50" />
                            </button>
                                <div className="absolute right-0 top-full mt-1 w-44 bg-[#1C1C1F] border border-white/10 rounded shadow-xl opacity-0 invisible group-hover/batchgen:opacity-100 group-hover/batchgen:visible group-focus-within/batchgen:opacity-100 group-focus-within/batchgen:visible transition-all z-[100] py-1">
                                    <div
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-primary hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleBatchGenerateEntities(null)}
                                    >
                                        {t('生成所有实体', 'Generate All Entities')} ({pendingBatchGenerateCounts.all})
                                    </div>
                                    <div
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-primary hover:bg-white/5 cursor-pointer whitespace-nowrap border-t border-white/5"
                                        onClick={() => handleBatchGenerateEntities('character')}
                                    >
                                        {t('仅生成角色', 'Generate Characters')} ({pendingBatchGenerateCounts.character})
                                    </div>
                                    <div
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-primary hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleBatchGenerateEntities('environment')}
                                    >
                                        {t('仅生成环境', 'Generate Environments')} ({pendingBatchGenerateCounts.environment})
                                    </div>
                                    <div
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-primary hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleBatchGenerateEntities('environment_main')}
                                    >
                                        {t('仅生成主环境', 'Generate Main ENVs')} ({pendingBatchGenerateCounts.environment_main})
                                    </div>
                                    <div
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-primary hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleBatchGenerateEntities('prop')}
                                    >
                                        {t('仅生成道具', 'Generate Props')} ({pendingBatchGenerateCounts.prop})
                                    </div>
                                    <div
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-primary hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleBatchGenerateEntities('cover_poster')}
                                    >
                                        {t('仅生成海报', 'Generate Posters')} ({pendingBatchGenerateCounts.poster})
                                    </div>
                                </div>
                            </div>
                            <button
                                onClick={handleStopSubjectBatchTasks}
                                disabled={!hasRunningSubjectBatchTask || isStoppingBatchGenerateEntities}
                                className="bg-[#111114] border border-white/10 rounded px-2 py-1 text-xs text-red-500 outline-none hover:border-red-500/50 disabled:opacity-50 transition-colors whitespace-nowrap"
                                title={t('停止当前批量任务（支持批量生图/批量提示词反推/批量参考生图）', 'Stop current batch task (supports batch generation / prompt reverse / reference generation)')}
                            >
                                {isStoppingBatchGenerateEntities ? (
                                    <span className="whitespace-nowrap">{t('停止中', 'Stopping')}</span>
                                ) : (
                                    <span className="whitespace-nowrap">{t('停止', 'Stop')}</span>
                                )}
                            </button>
                             <button
                                type="button"
                                onClick={handleBackfillEpisodeMediaFromLibrary}
                                disabled={isBackfillingEpisodeMedia || !currentEpisode?.id}
                                className="bg-[#111114] border border-white/10 rounded px-2 py-1 text-white outline-none hover:border-primary/50 disabled:opacity-50 transition-colors flex items-center justify-center"
                                title={t('素材库回填：关联当前分集最新生成的素材', 'Library backfill: link latest generated assets for the current episode')}
                                aria-label={t('素材库回填', 'Library Backfill')}
                            >
                                {isBackfillingEpisodeMedia ? (
                                    <Loader2 size={16} className="animate-spin" />
                                ) : (
                                    <LinkIcon size={16} />
                                )}
                            </button>
                            <button
                                type="button"
                                onClick={handleAutoReuseBoundDependencies}
                                disabled={isAutoReusingAssets}
                                className="bg-[#111114] border border-white/10 rounded px-2 py-1 text-white outline-none hover:border-primary/50 disabled:opacity-50 transition-colors flex items-center justify-center"
                                title={t(
                                    entityEpisodeScope === 'current'
                                        ? '自动复用：当前分集里已有资产依赖的主体，改用最近的上一集同类型、同名主体的当前图片'
                                        : '自动复用：整个项目里已有资产依赖的主体，改用最近的上一集同类型、同名主体的当前图片',
                                    entityEpisodeScope === 'current'
                                        ? 'Auto reuse: for current-episode subjects with asset dependencies, copy the current image of the same-type, same-named subject in the nearest previous episode'
                                        : 'Auto reuse: for project subjects with asset dependencies, copy the current image of the same-type, same-named subject in the nearest previous episode'
                                )}
                                aria-label={t('自动复用', 'Auto Reuse')}
                            >
                                {isAutoReusingAssets ? (
                                    <Loader2 size={16} className="animate-spin" />
                                ) : (
                                    <Copy size={16} />
                                )}
                            </button>
                            <TabMediaRefreshButton
                                onClick={() => onMediaRefreshRequest?.()}
                                loading={entityListLoading}
                                uiLang={uiLang}
                                compact
                                className="bg-[#111114] border-white/10 rounded px-2 py-1"
                            />
                            <button
                                type="button"
                                onClick={() => setTrashModalOpen(true)}
                                className="bg-[#111114] border border-white/10 rounded px-2 py-1 text-white outline-none hover:border-primary/50 transition-colors flex items-center justify-center"
                                title={t('回收站', 'Recycle Bin')}
                                aria-label={t('回收站', 'Recycle Bin')}
                            >
                                <RotateCcw size={16} />
                            </button>
                            <div className="relative group/deleteall">
                                <button 
                                    onClick={() => handleDeleteAllEntities(null)}
                                    className="bg-[#111114] border border-white/10 rounded px-2 py-1 text-xs text-white hover:text-red-400 outline-none hover:border-red-500/50 transition-colors flex items-center justify-center relative pr-6"
                                    title={t('删除主体资产', 'Delete Subjects')}
                                >
                                    <Trash2 size={16} />
                                    <ChevronDown size={14} className="absolute right-1 text-white/50" />
                                </button>
                                <div className="absolute right-0 top-full mt-1 w-40 bg-[#1C1C1F] border border-white/10 rounded shadow-xl opacity-0 invisible group-hover/deleteall:opacity-100 group-hover/deleteall:visible group-focus-within/deleteall:opacity-100 group-focus-within/deleteall:visible transition-all z-[100] py-1">
                                    <div 
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-red-400 hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleDeleteAllEntities(null)}
                                    >
                                        {t('删除所有实体', 'Delete All Entities')}
                                    </div>
                                    <div 
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-red-400 hover:bg-white/5 cursor-pointer whitespace-nowrap border-t border-white/5"
                                        onClick={() => handleDeleteAllEntities('character')}
                                    >
                                        {t('仅删除角色', 'Delete Characters')}
                                    </div>
                                    <div 
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-red-400 hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleDeleteAllEntities('environment')}
                                    >
                                        {t('仅删除环境', 'Delete Environments')}
                                    </div>
                                    <div 
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-red-400 hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleDeleteAllEntities('environment_main')}
                                    >
                                        {t('仅删除主环境', 'Delete Main ENVs')}
                                    </div>
                                    <div 
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-red-400 hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleDeleteAllEntities('prop')}
                                    >
                                        {t('仅删除道具', 'Delete Props')}
                                    </div>
                                    <div 
                                        className="px-3 py-1.5 text-xs text-white/80 hover:text-red-400 hover:bg-white/5 cursor-pointer whitespace-nowrap"
                                        onClick={() => handleDeleteAllEntities('cover_poster')}
                                    >
                                        {t('仅删除海报', 'Delete Posters')}
                                    </div>
                                </div>
                            </div>
                            <button
                                onClick={openAiEntityCreateModal}
                                className="bg-[#111114] border border-white/10 rounded px-2 py-1 text-white outline-none hover:border-primary/50 transition-colors flex items-center justify-center"
                                title={t('按 subjects index + entity_design 自动新增实体', 'Add entities via subjects index + entity_design')}
                                aria-label={t('新增资产', 'Add Asset')}
                            >
                                <Plus size={16} />
                            </button>
                        </div>
                    </div>
                </div>
            </div>

            {/* Batch Status Bar */}
            {isBatchGeneratingEntities && batchEntityProgress && (
                <div className="mb-4 bg-primary/10 border border-primary/20 rounded-lg p-3 flex items-center justify-between text-xs text-primary">
                    <span className="font-bold flex items-center gap-2">
                         <RefreshCw className="animate-spin" size={12} />
                         {batchEntityProgress.status}
                    </span>
                    <span className="font-mono">{Math.round((batchEntityProgress.current / batchEntityProgress.total) * 100)}%</span>
                </div>
            )}
            {isBatchAnalyzingEntities && batchAnalyzeProgress && (
                <div className="mb-4 bg-indigo-500/10 border border-indigo-400/20 rounded-lg p-3 flex items-center justify-between text-xs text-indigo-200">
                    <span className="font-bold flex items-center gap-2">
                        <RefreshCw className="animate-spin" size={12} />
                        {batchAnalyzeProgress.status}
                    </span>
                    <span className="font-mono">{Math.round((batchAnalyzeProgress.current / batchAnalyzeProgress.total) * 100)}%</span>
                </div>
            )}
            {isBatchReconstructingEntities && batchReconstructProgress && (
                <div className="mb-4 bg-violet-500/10 border border-violet-400/20 rounded-lg p-3 flex items-center justify-between text-xs text-violet-100">
                    <span className="font-bold flex items-center gap-2">
                        <RefreshCw className="animate-spin" size={12} />
                        {batchReconstructProgress.status}
                    </span>
                    <span className="font-mono">{Math.round((batchReconstructProgress.current / batchReconstructProgress.total) * 100)}%</span>
                </div>
            )}
            
            <div className="grid grid-cols-[repeat(auto-fill,minmax(280px,1fr))] gap-6 w-full">
                
                
                {(() => {
                    const dependedKeys = new Set();
                    (allEntities || entities || []).forEach(ent => {
                        const deps = parseVisualDependencies(ent?.visual_dependencies);
                        if (deps && deps.length > 0) {
                            deps.forEach(dep => {
                                const key = normalizeSubjectKeyForDeps(dep);
                                if (key) dependedKeys.add(key);
                            });
                        }
                    });

                    return entities.map((entity, entityIndex) => {
                        const trackedJob = subjectImageJobs[String(entity.id)];
                        const isBatchPending = !trackedJob && isBatchGeneratingEntities && !entity.image_url;
                        const imageActionLocked = isSubjectImageActionLocked(entity) || isBatchPending;
                        const hasRunningSubjectImageJob = Boolean(trackedJob) || isBatchPending;
                        const stableEntityId = String(entity?.id || '').trim();
                        const stableEntityImageUrl = String(entity?.image_url || '').trim();
                        const recentImage = recentlyCompletedSubjectImageUrlsRef.current?.[stableEntityId] || null;
                        const recentImageUrl = String(recentImage?.imageUrl || '').trim();
                        const recentUpdatedAt = Number(recentImage?.updatedAt || 0) || 0;
                        const isRecentlyCompletedImage = Boolean(
                            stableEntityImageUrl
                            && recentImageUrl
                            && stableEntityImageUrl === recentImageUrl
                            && recentUpdatedAt > 0
                            && (Date.now() - recentUpdatedAt) < RECENT_SUBJECT_IMAGE_URL_TTL_MS
                        );
                        const isAnalyzing = Boolean(analyzingEntities[String(entity.id)]);
                        let attrs = {};
                        try {
                            attrs = entity.custom_attributes
                                ? (typeof entity.custom_attributes === 'string'
                                    ? JSON.parse(entity.custom_attributes)
                                    : entity.custom_attributes)
                                : {};
                        } catch {
                            attrs = {};
                        }
                        return (
                        <div
                            key={entity.id}
                            onClick={() => { setViewingEntity(entity); setViewingEntityTab('generate'); setAdvancedInstruction(''); setRefImage(null); setExcludedVisualDepKeys([]); }}
                            className={`bg-card/90 border rounded-2xl overflow-hidden relative group w-full cursor-pointer hover:border-primary/40 hover:-translate-y-1 hover:shadow-[0_8px_30px_rgb(0,0,0,0.5)] shadow-[0_4px_20px_rgb(0,0,0,0.3)] transition-all duration-300 min-h-[260px] flex flex-col ${(() => {
                                const deps = parseVisualDependencies(entity.visual_dependencies);
                                const hasDependencies = deps && deps.length > 0;
                                const isDependedOn = dependedKeys.has(normalizeSubjectKeyForDeps(entity.name)) || (entity.name_en && dependedKeys.has(normalizeSubjectKeyForDeps(entity.name_en)));
                                const isCharacter = entity.type === 'character';
                                if (hasDependencies || isDependedOn) {
                                    return (hasDependencies && isCharacter) ? 'border-amber-500/40 shadow-[0_0_10px_rgba(245,158,11,0.05)]' : (isDependedOn && !hasDependencies ? 'border-emerald-500/40 shadow-[0_0_10px_rgba(16,185,129,0.05)]' : 'border-sky-500/40 shadow-[0_0_10px_rgba(14,165,233,0.05)]');
                                }
                                return 'border-white/10';
                            })()}`}
                        >
                        <div className="relative aspect-video w-full overflow-hidden bg-black">
                            {(trackedJob || isBatchPending) && (
                                <div className="absolute top-2 left-2 z-30 px-2 py-1 rounded-md bg-amber-500/20 border border-amber-400/40 text-amber-100 text-[10px] font-bold flex items-center gap-1">
                                    {stoppingSubjectImageJobs[String(entity.id)] ? <Loader2 className="animate-spin" size={10} /> : <RefreshCw className="animate-spin" size={10} />}
                                    {stoppingSubjectImageJobs[String(entity.id)]
                                        ? t('停止中', 'Stopping')
                                        : isBatchPending
                                            ? t('排队中', 'Queued')
                                        : String(trackedJob?.status || '').toLowerCase() === 'persisting'
                                            ? t('待文件落库', 'Persisting')
                                        : String(trackedJob?.status || '').toLowerCase() === 'running'
                                            ? t('运行中', 'Running')
                                            : String(trackedJob?.status || '').toLowerCase() === 'queued'
                                                ? t('排队中', 'Queued')
                                                : t('生成中', 'Generating')}
                                </div>
                            )}
                            {(!trackedJob && !isBatchPending && isAnalyzing) && (
                                <div className="absolute inset-0 z-40 bg-black/60 backdrop-blur-sm flex flex-col items-center justify-center">
                                    <Loader2 className="animate-spin text-primary w-6 h-6 mb-1" />
                                    <span className="text-primary/90 text-xs font-bold">{t('分析中...', 'Analyzing...')}</span>
                                </div>
                            )}
                            {trackedJob && hasRunningSubjectImageJob && (
                                <button
                                    onClick={(e) => {
                                        e.stopPropagation();
                                        void handleForceStopSubjectImage(entity);
                                    }}
                                    disabled={Boolean(stoppingSubjectImageJobs[String(entity.id)])}
                                    className="absolute top-2 right-2 z-30 inline-flex items-center gap-1 rounded-md bg-red-500/80 hover:bg-red-500 text-white px-2 py-1 text-[10px] font-bold backdrop-blur-md disabled:opacity-60 disabled:cursor-not-allowed"
                                    title={t('停止该主体的后台图片任务', 'Stop this subject background image task')}
                                >
                                    {stoppingSubjectImageJobs[String(entity.id)] ? <Loader2 className="animate-spin" size={10} /> : <X size={10} />}
                                    <span>{stoppingSubjectImageJobs[String(entity.id)] ? t('停止中', 'Stopping') : t('停止', 'Stop')}</span>
                                </button>
                            )}

                            {(() => {
                                const isOssTemp = entityImageNeedsOssPersist(entity);
                                return (isOssTemp || isEntityAnalyzed(entity)) ? (
                                    <div className="absolute bottom-2 left-2 z-30 flex items-center gap-1">
                                        {isEntityAnalyzed(entity) && (
                                            <div 
                                                className="inline-flex items-center gap-1 rounded bg-emerald-500/90 text-emerald-950 px-1.5 py-0.5 text-[10px] font-bold shadow" 
                                                title={t('该实体已完成图片分析', 'This entity has completed image analysis')}
                                            >
                                                <Sparkles size={12} />
                                                <span>{t('已分析', 'Analyzed')}</span>
                                            </div>
                                        )}
                                        {isOssTemp && (
                                            <>
                                                <div 
                                                    className="inline-flex items-center gap-1 rounded bg-amber-500/90 text-amber-950 px-1.5 py-0.5 text-[10px] font-bold shadow" 
                                                    title={t('图片未持久化到OSS，目前为临时地址。', 'Image not yet persisted to OSS, using temporary link.')}
                                                >
                                                    <AlertTriangle size={12} />
                                                    <span>{t('临时图片', 'Temp')}</span>
                                                </div>
                                                <button
                                                    type="button"
                                                    onClick={(e) => {
                                                        e.stopPropagation();
                                                        handlePersistEntityImageToOss(entity);
                                                    }}
                                                    disabled={Boolean(entityOssPersistBusy[String(entity.id)])}
                                                    className="inline-flex items-center gap-1 rounded bg-amber-500 hover:bg-amber-400 disabled:opacity-60 disabled:cursor-not-allowed text-amber-950 px-1.5 py-0.5 text-[10px] font-bold shadow"
                                                >
                                                    {entityOssPersistBusy[String(entity.id)] ? (
                                                        <Loader2 className="w-3 h-3 animate-spin" />
                                                    ) : (
                                                        <Upload className="w-3 h-3" />
                                                    )}
                                                    <span>{entityOssPersistBusy[String(entity.id)] ? t('补传中', 'Uploading') : t('补传 OSS', 'Upload OSS')}</span>
                                                </button>
                                            </>
                                        )}
                                    </div>
                                ) : null;
                            })()}
                            {entity.image_url ? (
                                <SafeImage
                                    key={`${entity.image_url}:${mediaReloadTick}:${isRecentlyCompletedImage ? recentUpdatedAt : 0}`}
                                    src={entity.image_url}
                                    alt={entity.name}
                                    className="absolute inset-0 object-contain object-center w-full h-full"
                                    loading={entityIndex < 8 ? 'eager' : 'lazy'}
                                    fetchpriority={entityIndex < 4 ? 'high' : 'auto'}
                                    retryOnError={isRecentlyCompletedImage || String(trackedJob?.status || '').toLowerCase() === 'persisting'}
                                    retryDelays={[800, 1800, 3500, 6500, 10000]}
                                    fallback={<div className="absolute inset-0 flex items-center justify-center bg-white/5"><Users className="text-white/20" size={48} /></div>}
                                />
                            ) : entity.video_url ? (
                                <video
                                    key={`${entity.video_url}:${mediaReloadTick}`}
                                    src={getSafeMediaUrl(getFullUrl(entity.video_url))}
                                    className="absolute inset-0 object-contain w-full h-full"
                                    preload="metadata"
                                    muted
                                    playsInline
                                />
                            ) : (
                                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-white/5 px-4 text-center">
                                    <Users className="text-white/20" size={48} />
                                    <div className="text-[11px] font-bold uppercase tracking-[0.18em] text-white/55">{t('未绑定图片', 'No Linked Image')}</div>
                                    <div className="text-[10px] text-white/35">{t('可重新选择或生成主体图', 'Select or generate a subject image')}</div>
                                </div>
                            )}
                            {/* video / audio badge */}
                            {(entity.video_url || entity.audio_url) && (
                                <div className="absolute top-2 left-2 z-20 flex gap-1">
                                    {entity.video_url && !entity.image_url && (
                                        <span className="inline-flex items-center gap-0.5 rounded bg-blue-500/80 text-white px-1.5 py-0.5 text-[10px] font-bold" title={entity.video_url}>
                                            <Video size={10} /> {t('视频', 'Video')}
                                        </span>
                                    )}
                                    {entity.audio_url && (
                                        <span className="inline-flex items-center gap-0.5 rounded bg-purple-500/80 text-white px-1.5 py-0.5 text-[10px] font-bold" title={entity.audio_url}>
                                            🎵 {t('音频', 'Audio')}
                                        </span>
                                    )}
                                </div>
                            )}
                            <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-transparent z-10 pointer-events-none"></div>

                            <div className={`absolute right-2 z-20 opacity-0 group-hover:opacity-100 transition-opacity flex gap-2 flex-wrap justify-end p-1 max-w-[80%] ${hasRunningSubjectImageJob ? 'top-12' : 'top-2'}`}>
                                <button 
                                    onClick={(e) => { e.stopPropagation(); handleOpenImageModal(entity, 'library'); }}
                                    disabled={imageActionLocked}
                                    className="p-1.5 bg-black/50 hover:bg-black/80 rounded-full text-white backdrop-blur-md disabled:opacity-50 disabled:cursor-not-allowed"
                                    title={imageActionLocked ? t('图片任务运行中，不能更换图片', 'Image job is running; image changes are disabled') : t('更换图片（素材库/上传）', 'Change Image (Library/Upload)')}
                                >
                                    <ImagePlus size={16} />
                                </button>
                                <button 
                                    onClick={(e) => {
                                        e.stopPropagation();
                                        handleGenerateFromPage(entity, null, { skipManualRef: true });
                                    }}
                                    disabled={imageActionLocked}
                                    className="p-1.5 bg-black/50 hover:bg-black/80 rounded-full text-white backdrop-blur-md disabled:opacity-50 disabled:cursor-not-allowed"
                                    title={isGridCropDerivedEntity(entity) && derivedImageGenMode === 'regen'
                                        ? t('重生修正', 'Regen from cell')
                                        : t('生成图片', 'Generate Image')}
                                >
                                    <Wand2 size={16} />
                                </button>
                                {isMainEnvironmentEntity(entity) && (
                                    <>
                                    <button
                                        onClick={(e) => {
                                            e.stopPropagation();
                                            handleGenerateLayout(entity);
                                        }}
                                        disabled={imageActionLocked || layoutBusyId === String(entity.id)}
                                        className="p-1.5 bg-black/50 hover:bg-black/80 rounded-full text-white backdrop-blur-md disabled:opacity-50 disabled:cursor-not-allowed"
                                        title={t('生成白模', 'Generate white model')}
                                    >
                                        {layoutBusyId === String(entity.id)
                                            ? <RefreshCw className="animate-spin" size={16} />
                                            : <Box size={16} />}
                                    </button>
                                    <button
                                        onClick={(e) => {
                                            e.stopPropagation();
                                            openWhiteModelPreview(entity);
                                        }}
                                        disabled={!whiteModelPaintUrl(entity)}
                                        className="p-1.5 bg-black/50 hover:bg-black/80 rounded-full text-white backdrop-blur-md disabled:opacity-50 disabled:cursor-not-allowed"
                                        title={whiteModelPaintUrl(entity)
                                            ? t('查看白模', 'View white model')
                                            : t('还没有白模', 'No white model yet')}
                                    >
                                        <Eye size={16} />
                                    </button>
                                    <button
                                        onClick={(e) => {
                                            e.stopPropagation();
                                            openLayoutPlatePreview(entity);
                                        }}
                                        disabled={!layoutPlateUrl(entity)}
                                        className="p-1.5 bg-black/50 hover:bg-black/80 rounded-full text-white backdrop-blur-md disabled:opacity-50 disabled:cursor-not-allowed"
                                        title={layoutPlateUrl(entity)
                                            ? t('查看布局', 'View layout')
                                            : t('还没有布局板', 'No layout plate yet')}
                                    >
                                        <PanelsTopLeft size={16} />
                                    </button>
                                    <label
                                        onClick={(e) => e.stopPropagation()}
                                        className="flex items-center gap-1 rounded-full bg-black/50 px-2 py-1 text-[10px] text-white backdrop-blur-md"
                                        title={t('生成四宫格时，白模锁定朝向、大小和位置，不抄具体块体，颜色材质按文字', 'For the four-grid, the white model locks facing, size, and position. The clay block shapes are not copied. Color and material follow the text.')}
                                    >
                                        <input
                                            type="checkbox"
                                            checked={whiteModelAsReference}
                                            onChange={(e) => setWhiteModelAsReference(e.target.checked)}
                                            className="rounded bg-black/40 border-white/10"
                                        />
                                        {t('白模参考', 'Clay ref')}
                                    </label>
                                    </>
                                )}
                                
                                
                                {attrs?.cloned_from_entity_id && (
                                    <button
                                        onClick={(e) => { e.stopPropagation(); handleSyncFromOld(attrs?.cloned_from_entity_id, entity.id); }}
                                        className="p-1.5 bg-yellow-500/80 hover:bg-yellow-600 rounded-full text-white backdrop-blur-md"
                                        title={t('从源实体同步', 'Sync from Source')}
                                    >
                                        <RefreshCw size={16} />
                                    </button>
                                )}
                                <button
                                    onClick={(e) => {
                                        e.stopPropagation();
                                        void handleRemoveEntityImage(entity);
                                    }}
                                    disabled={imageActionLocked || !entity.image_url}
                                    className="p-1.5 bg-amber-500/80 hover:bg-amber-500 rounded-full text-white backdrop-blur-md disabled:opacity-50 disabled:cursor-not-allowed"
                                    title={imageActionLocked ? t('图片任务运行中，不能移除图片', 'Image job is running; image removal is disabled') : t('移除图片关联', 'Remove image association')}
                                >
                                    <Unlink size={16} />
                                </button>
                                
                                <button 
                                    onClick={(e) => handleDeleteEntity(e, entity)}
                                    className="p-1.5 bg-red-500/80 hover:bg-red-600 rounded-full text-white backdrop-blur-md"
                                    title={t('删除实体', 'Delete Entity')}
                                >
                                    <Trash2 size={16} />
                                </button>
                            </div>
                        </div>

                        <div className="p-3 border-t border-white/10 flex-1 flex flex-col">
                            <div className="flex items-start justify-between gap-2">
                                <div className="font-bold text-white capitalize truncate">{entity.name}</div>
                                {(() => {
                                    const dependencies = parseVisualDependencies(entity.visual_dependencies);
                                    const hasDependencies = dependencies && dependencies.length > 0;
                                    const isDependedOn = dependedKeys.has(normalizeSubjectKeyForDeps(entity.name)) || (entity.name_en && dependedKeys.has(normalizeSubjectKeyForDeps(entity.name_en)));
                                    const isCharacter = entity.type === 'character';

                                    return (hasDependencies || isDependedOn) ? (
                                        <div className="flex items-center gap-1.5 shrink-0 overflow-hidden flex-wrap justify-end max-w-[65%]">
                                            {hasDependencies && (
                                                <span
                                                    className={`shrink-0 inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded border ${isCharacter ? 'border-amber-300/40 text-amber-200 bg-amber-500/20' : 'border-sky-300/40 text-sky-200 bg-sky-500/20'}`}
                                                    title={dependencies.map((depToken) => {
                                                        const depEntity = resolveDependencyEntity(depToken, allEntities, entity?.episode_id, dependencyEpisodeNumberOf(episodes));
                                                        const info = getDependencySourceInfo(depEntity, entity, depToken);
                                                        return info?.fullTitle || depToken;
                                                    }).join('\n')}
                                                >
                                                    <LinkIcon size={10} />
                                                    {isCharacter ? t('角色依赖', 'Role Dependency') : t('有依赖', 'Has Dependency')}
                                                </span>
                                            )}
                                            {isDependedOn && (
                                                <span className="shrink-0 inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded border border-emerald-300/40 text-emerald-200 bg-emerald-500/20" title={t('作为其它资产的源', 'Source for other assets')}>
                                                    <LinkIcon size={10} />
                                                    {t('被依赖', 'Depended')}
                                                </span>
                                            )}
                                        </div>
                                    ) : null;
                                })()}
                            </div>
                            <div className="text-[10px] text-white/55 uppercase tracking-[0.16em] mt-1">{subTab}</div>
                            <div className="mt-3 text-[10px] text-white/45 uppercase tracking-[0.16em]">{t('Subject介绍', 'Subject Intro')}</div>
                            <div className="text-xs text-white/70 mt-1 line-clamp-3 leading-relaxed min-h-[3.5rem]">
                                {assetCardIntro(entity) || t('暂无介绍，点击卡片可编辑主体描述。', 'No intro yet. Click the card to edit subject description.')}
                            </div>
                        </div>
                    </div>
                    );
                })})()}

                {entityListLoading && entities.length === 0 && Array.from({ length: 8 }).map((_, idx) => (
                    <div
                        key={`subject-skeleton-${idx}`}
                        className="border border-white/10 rounded-xl bg-white/[0.02] animate-pulse overflow-hidden"
                    >
                        <div className="aspect-video bg-white/10" />
                        <div className="p-3">
                            <div className="h-4 rounded bg-white/10 w-2/3 mb-2" />
                            <div className="h-3 rounded bg-white/10 w-1/3 mb-3" />
                            <div className="h-3 rounded bg-white/10 w-full mb-1.5" />
                            <div className="h-3 rounded bg-white/10 w-5/6" />
                        </div>
                    </div>
                ))}
            </div>

            {entityListLoading && entities.length === 0 && (
                <div className="mt-4 flex items-center gap-2 text-xs text-muted-foreground">
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    {t('主体加载中...', 'Loading subjects...')}
                </div>
            )}

            <AnimatePresence>
                {showAiEntityCreateModal && (
                    <AiEntityCreateDialog
                        isOpen={showAiEntityCreateModal}
                        onClose={() => setShowAiEntityCreateModal(false)}
                        onGenerateText={handleGenerateEntityFromText}
                        onGenerateImage={handleGenerateEntityFromImage}
                        onGenerateDerived={handleGenerateDerivedEntity}
                        entities={allEntities}
                        episodes={episodes}
                        currentEpisode={currentEpisode}
                        isGeneratingRow={isGeneratingRow}
                    />
                )}
            </AnimatePresence>

            {/* Entity Detail Modal */}
            <AnimatePresence>
                {viewingEntity && (
                    (() => {
                        const viewingEntityImageLocked = isSubjectImageActionLocked(viewingEntity);
                        return (
                    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-8" onClick={() => { setViewingEntity(null); setRefImage(null); }}>
                        <motion.div 
                            initial={{ opacity: 0, scale: 0.95 }}
                            animate={{ opacity: 1, scale: 1 }}
                            exit={{ opacity: 0, scale: 0.95 }}
                            onClick={(e) => e.stopPropagation()}
                            className="bg-[#1e1e1e] border border-white/10 rounded-2xl w-full max-w-5xl h-[80vh] flex shadow-2xl overflow-hidden"
                        >
                            {/* Left: Image */}
                            <div className="w-1/2 bg-black relative z-0 isolate flex flex-col min-h-0">
                                <div className="flex-1 relative z-0 flex items-center justify-center min-h-0 overflow-hidden">
                                {viewingEntity.image_url ? (
                                    <>
                                        <SafeImage src={viewingEntity.image_url} alt={viewingEntity.name} className="w-full h-full object-contain" {...getSubjectImageRetryProps(viewingEntity.id, viewingEntity.image_url)} fallback={<div className="w-full h-full flex flex-col items-center justify-center text-white/20"><Users size={64} /><span className="mt-4 text-sm font-bold uppercase">{t('无图片', 'No Image')}</span></div>} />
                                        {!entityImageNeedsOssPersist(viewingEntity) && (
                                            <div className="absolute bottom-0 inset-x-0 z-10 bg-gradient-to-t from-black/95 via-black/75 to-transparent px-4 pb-3 pt-10 pointer-events-none">
                                                <div className="text-[9px] uppercase tracking-wider text-white/45 mb-0.5">{t('图片链接', 'Image URL')}</div>
                                                <div
                                                    className="text-[10px] font-mono text-white/70 break-all line-clamp-2 pointer-events-auto select-all"
                                                    title={getFullUrl(viewingEntity.image_url)}
                                                >
                                                    {getFullUrl(viewingEntity.image_url)}
                                                </div>
                                            </div>
                                        )}
                                    </>
                                ) : (
                                    <div className="flex flex-col items-center justify-center px-8 text-center text-white/20">
                                        <Users size={64} />
                                        <span className="mt-4 text-sm font-bold uppercase tracking-[0.18em]">{t('图片已移除', 'Image Unlinked')}</span>
                                        <span className="mt-2 text-xs text-white/45">{t('当前主体未绑定图片，可重新选择素材或直接生成新图。', 'This subject has no linked image. Select media again or generate a new one.')}</span>
                                    </div>
                                )}
                                
                                {viewingEntity.id !== 'new' && entityImageNeedsOssPersist(viewingEntity) && (
                                    <div className="absolute bottom-4 left-4 right-4 z-20 rounded-lg border border-amber-400/40 bg-amber-500/15 p-3 space-y-2 backdrop-blur-sm">
                                        <div className="flex items-start gap-2 text-amber-100">
                                            <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
                                            <div className="space-y-1 text-xs leading-relaxed">
                                                <div className="font-bold">{t('图片尚未持久化到 OSS', 'Image not persisted to OSS')}</div>
                                                <div>{t('当前为供应商临时地址，可能会过期。请尽快补传到 OSS。', 'The current link is a temporary provider URL and may expire. Upload it to OSS as soon as possible.')}</div>
                                                {String(viewingEntity?.image_url || '').trim() && (
                                                    <div className="pt-1 font-mono text-[10px] text-amber-50/80 break-all select-all">
                                                        {getFullUrl(viewingEntity.image_url)}
                                                    </div>
                                                )}
                                            </div>
                                        </div>
                                        <button
                                            type="button"
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                void handlePersistEntityImageToOss(viewingEntity);
                                            }}
                                            disabled={Boolean(entityOssPersistBusy[String(viewingEntity?.id || '')])}
                                            className="inline-flex items-center gap-1.5 rounded-md bg-amber-500 hover:bg-amber-400 disabled:opacity-60 disabled:cursor-not-allowed text-amber-950 px-3 py-1.5 text-xs font-bold"
                                        >
                                            {entityOssPersistBusy[String(viewingEntity?.id || '')] ? (
                                                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                            ) : (
                                                <Upload className="w-3.5 h-3.5" />
                                            )}
                                            <span>{entityOssPersistBusy[String(viewingEntity?.id || '')] ? t('补传中...', 'Uploading...') : t('补传 OSS', 'Upload to OSS')}</span>
                                        </button>
                                    </div>
                                )}

                                {viewingEntity.id !== 'new' && (
                                    <div className="absolute top-4 left-4 flex gap-2 z-10">
                                         
                                         <button
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                setViewingEntity(null); 
                                                handleOpenImageModal(viewingEntity, 'library');
                                            }}
                                            disabled={viewingEntityImageLocked}
                                            className="p-3 bg-black/50 hover:bg-black/80 rounded-full text-white backdrop-blur-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                                                          title={viewingEntityImageLocked ? t('图片任务运行中，不能更换图片', 'Image job is running; image changes are disabled') : t('更换图片', 'Change Image')}
                                         >
                                             <ImagePlus size={20} />
                                         </button>
                                         <button
                                            onClick={(e) => {
                                                e.stopPropagation();
                                                void handleRemoveEntityImage(viewingEntity);
                                            }}
                                            disabled={viewingEntityImageLocked || !viewingEntity.image_url}
                                            className="p-3 bg-amber-500/80 hover:bg-amber-500 text-white rounded-full backdrop-blur-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed shadow-lg border border-white/10"
                                                          title={viewingEntityImageLocked ? t('图片任务运行中，不能移除图片', 'Image job is running; image removal is disabled') : t('移除图片关联', 'Remove image association')}
                                         >
                                             <Unlink size={20} />
                                         </button>
                                         
                                         
                                    </div>
                                )}
                                </div>
                                {viewingEntity.image_url && (
                                    <AssetPreviewMetaBar
                                        asset={entityDetailLinkedAsset || { url: viewingEntity.image_url, type: 'image', meta_info: {} }}
                                        t={t}
                                        loading={entityMetaProbing || (assetsLoading && !entityDetailLinkedAsset)}
                                        emptyHint={t('暂无元数据，正在尝试从素材库读取…', 'No metadata yet. Reading from asset library...')}
                                    />
                                )}
                            </div>
                            
                            {/* Right: Info */}
                            <div className="w-1/2 relative z-10 flex flex-col h-full bg-[#1e1e1e]">
                                <div className="p-6 border-b border-white/10 flex justify-between items-start">
                                    <div className="flex-1 mr-4">
                                        <input 
                                            value={viewingEntity.name || ''}
                                            onChange={(e) => {
                                                const val = e.target.value;
                                                setViewingEntity(prev => ({ ...prev, name: val }));
                                            }}
                                            onBlur={(e) => handleFieldUpdate('name', e.target.value)}
                                            className="text-3xl font-bold font-serif mb-1 bg-transparent border-b border-transparent hover:border-white/10 focus:border-primary outline-none w-full transition-colors truncate"
                                            placeholder="Entity Name"
                                        />
                                        <input 
                                            value={viewingEntity.name_en || ''} 
                                            onChange={(e) => setViewingEntity(prev => ({ ...prev, name_en: e.target.value }))}
                                            onBlur={(e) => handleFieldUpdate('name_en', e.target.value)}
                                            className="text-lg text-muted-foreground font-mono bg-transparent border-b border-transparent hover:border-white/10 focus:border-primary outline-none w-full transition-colors"
                                            placeholder="English Name"
                                        />
                                    </div>
                                    <button
                                        onClick={() => { setViewingEntity(null); setRefImage(null); }}
                                        className="p-2 hover:bg-white/10 rounded-full text-muted-foreground hover:text-white transition-colors"
                                    >
                                        <X size={24} />
                                    </button>
                                </div>

                                <div className="flex border-b border-white/10 bg-black/20">
                                    {['info', 'video', 'audio', 'generate', 'advanced'].map(tab => (
                                        <button
                                            key={tab}
                                            onClick={() => setViewingEntityTab(tab)}
                                            className={`flex-1 py-3 text-xs font-bold uppercase tracking-wider transition-all border-b-2 ${
                                                viewingEntityTab === tab
                                                ? 'border-primary text-primary bg-primary/5'
                                                : 'border-transparent text-muted-foreground hover:text-white hover:bg-white/5'
                                            }`}
                                        >
                                            {tab === 'info'
                                                ? t('主体信息', 'Info')
                                                : tab === 'video'
                                                    ? t('视频', 'Video')
                                                    : tab === 'audio'
                                                        ? t('音频', 'Audio')
                                                        : tab === 'generate'
                                                            ? t('设计资产', 'Generate Asset')
                                                            : t('修改资产', 'Modify Asset')}
                                        </button>
                                    ))}
                                </div>

                                {reconstructProgress && (
                                    <div className="px-6 py-3 border-b border-white/10 bg-primary/5">
                                        <div className="flex items-center justify-between text-xs mb-2">
                                            <span className="font-bold text-primary flex items-center gap-2">
                                                <RefreshCw className={`${isReconstructingEntity ? 'animate-spin' : ''}`} size={12} />
                                                {reconstructProgress.label}
                                            </span>
                                            <span className="font-mono text-primary">{reconstructProgress.percent}%</span>
                                        </div>
                                        <div className="w-full h-1.5 rounded-full bg-black/30 overflow-hidden">
                                            <div className="h-full bg-primary transition-all duration-300" style={{ width: `${reconstructProgress.percent}%` }} />
                                        </div>
                                    </div>
                                )}
                                
                                <div className="flex-1 overflow-y-auto p-6 space-y-6 custom-scrollbar">
                                    {viewingEntityImageLocked && (
                                        <div className="rounded border border-amber-400/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-100 flex items-center justify-between gap-3">
                                            <div className="flex items-center gap-2">
                                                {stoppingSubjectImageJobs[String(viewingEntity.id)] ? <Loader2 className="animate-spin" size={12} /> : <RefreshCw className="animate-spin" size={12} />}
                                                {stoppingSubjectImageJobs[String(viewingEntity.id)]
                                                    ? t('该主体停止请求发送中，请稍候。', 'Stop request is being sent for this subject. Please wait.')
                                                    : String(subjectImageJobs[String(viewingEntity.id)]?.status || '').toLowerCase() === 'persisting'
                                                        ? t('该主体已完成生成，待文件落库后会自动加载稳定图片地址。', 'This subject finished generation and is waiting for file persistence. The stable image URL will load automatically once ready.')
                                                    : String(subjectImageJobs[String(viewingEntity.id)]?.status || '').toLowerCase() === 'running'
                                                        ? t('该主体正在运行中，即使关闭窗口也会继续。', 'This subject is running in background and will continue even if you close this window.')
                                                        : String(subjectImageJobs[String(viewingEntity.id)]?.status || '').toLowerCase() === 'queued'
                                                            ? t('该主体正在排队中，开始后将自动运行。', 'This subject is queued and will run automatically once started.')
                                                            : t('该主体正在生成中，即使关闭窗口也会继续。', 'This subject is generating in background and will continue even if you close this window.')}
                                            </div>
                                            <button
                                                type="button"
                                                onClick={() => handleForceStopSubjectImage(viewingEntity)}
                                                disabled={Boolean(stoppingSubjectImageJobs[String(viewingEntity.id)])}
                                                className="shrink-0 inline-flex items-center gap-1 rounded border border-red-400/30 bg-red-500/15 px-2 py-1 text-[11px] font-bold text-red-100 hover:bg-red-500/25 transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
                                                title={t('强制停止该主体的后台图片任务，并解除当前运行状态', 'Force-stop this subject background image task and clear the current running state')}
                                            >
                                                {stoppingSubjectImageJobs[String(viewingEntity.id)] ? <Loader2 className="animate-spin" size={12} /> : <X size={12} />}
                                                {stoppingSubjectImageJobs[String(viewingEntity.id)] ? t('停止中', 'Stopping') : t('停止', 'Stop')}
                                            </button>
                                        </div>
                                    )}
                                    {viewingEntityTab === 'info' && (
                                        <div className="space-y-6">
                                    {/* Action Buttons */}
                                    <div className="flex gap-2">
                                        {(typeof viewingEntity.custom_attributes === 'string' ? JSON.parse(viewingEntity.custom_attributes) : (viewingEntity.custom_attributes || {})).cloned_from_entity_id && (
                                            <button onClick={() => handleSyncFromOld((typeof viewingEntity.custom_attributes === 'string' ? JSON.parse(viewingEntity.custom_attributes) : (viewingEntity.custom_attributes || {})).cloned_from_entity_id, viewingEntity.id)} className="px-3 py-1.5 bg-yellow-500/20 text-yellow-300 text-xs font-bold rounded-lg border border-yellow-500/30 hover:bg-yellow-500/30 flex items-center justify-center gap-1 transition-colors">
                                                <RefreshCw size={14} />
                                                {t('从源实体同步', 'Sync from Source')}
                                            </button>
                                        )}
                                        
                                        
                                    </div>
                                    {/* Role & Archetype Tags */}
                                    <div className="flex flex-wrap gap-2">
                                        {['role', 'archetype', 'gender'].map(field => (
                                            <input
                                                key={field}
                                                value={viewingEntity[field] || ''}
                                                onChange={(e) => setViewingEntity(prev => ({ ...prev, [field]: e.target.value }))}
                                                onBlur={(e) => handleFieldUpdate(field, e.target.value)}
                                                placeholder={field}
                                                className="px-3 py-1 bg-white/5 text-xs font-bold uppercase tracking-wider rounded-full border border-transparent focus:border-primary outline-none text-center min-w-[60px]"
                                            />
                                        ))}
                                    </div>

                                    {/* Main environments show the design opening. Other assets fall back to the generation prompt. */}
                                    <div className="space-y-2">
                                        <h4 className="text-xs font-bold uppercase text-muted-foreground flex items-center gap-2">
                                            <FileText size={12} /> Description
                                        </h4>
                                        <textarea 
                                            value={isMainEnvironmentEntity(viewingEntity)
                                                ? mainEnvironmentDesignDescription(viewingEntity)
                                                : stripMainEnvironmentDraftWrapper(viewingEntity.description || viewingEntity.generation_prompt_cn || '')}
                                            onChange={(e) => {
                                                const next = e.target.value;
                                                setViewingEntity((prev) => (
                                                    isMainEnvironmentEntity(prev)
                                                        ? withMainEnvironmentOpening(prev, next)
                                                        : { ...prev, description: next }
                                                ));
                                            }}
                                            onBlur={(e) => {
                                                const next = e.target.value;
                                                if (!isMainEnvironmentEntity(viewingEntity) || viewingEntity.id === 'new') {
                                                    handleFieldUpdate('description', next);
                                                    return;
                                                }
                                                const updated = withMainEnvironmentOpening(viewingEntity, next);
                                                setViewingEntity(updated);
                                                setEntities((prev) => prev.map((ent) => (String(ent.id) === String(updated.id) ? updated : ent)));
                                                setAllEntities((prev) => prev.map((ent) => (String(ent.id) === String(updated.id) ? updated : ent)));
                                                updateEntity(updated.id, { description: next, main_environment_opening: next }).catch(console.error);
                                            }}
                                            className={`w-full text-sm leading-relaxed text-white/80 bg-transparent border border-transparent hover:border-white/10 focus:border-primary focus:bg-white/5 rounded p-2 outline-none transition-colors ${isMainEnvironmentEntity(viewingEntity) ? 'min-h-[270px] resize-y' : 'h-24 resize-none'}`}
                                            placeholder="Enter description..."
                                        />
                                    </div>

                                    {/* Media URLs */}
                                    <div className="space-y-2">
                                        <h4 className="text-xs font-bold uppercase text-muted-foreground flex items-center gap-2">
                                            <LinkIcon size={12} /> {t('媒体链接', 'Media URLs')}
                                        </h4>
                                        <div className="bg-black/20 rounded-lg border border-white/5 divide-y divide-white/5">
                                            {[
                                                { field: 'image_url', label: t('图片', 'Image') },
                                                { field: 'video_url', label: t('视频', 'Video') },
                                                { field: 'audio_url', label: t('音频', 'Audio') },
                                            ].map(({ field, label }) => {
                                                const rawUrl = String(viewingEntity?.[field] || '').trim();
                                                const displayUrl = rawUrl ? getFullUrl(rawUrl) : '';
                                                const isImageTemp = field === 'image_url' && rawUrl && entityImageNeedsOssPersist(viewingEntity);
                                                return (
                                                    <div key={field} className="p-3 space-y-1.5">
                                                        <div className="flex items-center justify-between gap-2">
                                                            <span className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">{label}</span>
                                                            {isImageTemp && (
                                                                <span className="inline-flex items-center gap-1 rounded bg-amber-500/20 px-1.5 py-0.5 text-[9px] font-bold text-amber-100">
                                                                    <AlertTriangle size={10} /> {t('临时', 'Temp')}
                                                                </span>
                                                            )}
                                                        </div>
                                                        {rawUrl ? (
                                                            <>
                                                                <div className="text-[11px] font-mono text-white/75 break-all leading-relaxed select-all">{displayUrl}</div>
                                                                <div className="flex flex-wrap gap-2 pt-0.5">
                                                                    <a
                                                                        href={displayUrl}
                                                                        target="_blank"
                                                                        rel="noreferrer"
                                                                        className="inline-flex items-center gap-1 rounded bg-white/5 px-2 py-1 text-[10px] text-white/80 hover:bg-white/10"
                                                                    >
                                                                        <Maximize2 size={10} /> {t('打开', 'Open')}
                                                                    </a>
                                                                    <button
                                                                        type="button"
                                                                        onClick={() => void copyEntityDetailUrl(rawUrl, label)}
                                                                        className="inline-flex items-center gap-1 rounded bg-white/5 px-2 py-1 text-[10px] text-white/80 hover:bg-white/10"
                                                                    >
                                                                        <Copy size={10} /> {t('复制', 'Copy')}
                                                                    </button>
                                                                </div>
                                                            </>
                                                        ) : (
                                                            <div className="text-[11px] text-white/35">{t('未绑定', 'Not linked')}</div>
                                                        )}
                                                    </div>
                                                );
                                            })}
                                        </div>
                                    </div>

                                    {isMainEnvironmentEntity(viewingEntity) && (() => {
                                        const cellRows = mainQuadCellAddresses(viewingEntity);
                                        const hasImage = Boolean(String(viewingEntity?.image_url || '').trim());
                                        if (!cellRows.length && !hasImage) return null;
                                        const splitting = quadSplitEntityId === String(viewingEntity?.id || '');
                                        return (
                                            <div className="space-y-2">
                                                <div className="flex items-center justify-between gap-2">
                                                    <h4 className="text-xs font-bold uppercase text-muted-foreground flex items-center gap-2">
                                                        <LinkIcon size={12} /> {t('四宫分图', 'Four-grid cells')}
                                                    </h4>
                                                    {hasImage && viewingEntity.id !== 'new' ? (
                                                        <button
                                                            type="button"
                                                            onClick={() => { void splitMainEnvironmentQuad(viewingEntity); }}
                                                            disabled={splitting}
                                                            className="inline-flex items-center gap-1 rounded bg-white/10 px-2 py-1 text-[10px] font-bold text-white/80 hover:bg-white/15 disabled:cursor-not-allowed disabled:opacity-50"
                                                        >
                                                            {splitting ? <Loader2 className="animate-spin" size={10} /> : <Crop size={10} />}
                                                            {splitting
                                                                ? t('拆切中...', 'Splitting...')
                                                                : (cellRows.length ? t('重新拆切', 'Split again') : t('拆切四宫格', 'Split four-grid'))}
                                                        </button>
                                                    ) : null}
                                                </div>
                                                {cellRows.length ? (
                                                    <div className="bg-black/20 rounded-lg border border-white/5 divide-y divide-white/5">
                                                        {cellRows.map((row) => {
                                                            const displayUrl = getFullUrl(row.url);
                                                            const label = `${row.position}${row.degree != null ? ` ${row.degree}°` : ''}`;
                                                            return (
                                                                <div key={row.position} className="p-3 space-y-1.5">
                                                                    <span className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">{label}</span>
                                                                    <div className="text-[11px] font-mono text-white/75 break-all leading-relaxed select-all">{displayUrl}</div>
                                                                    <div className="flex flex-wrap gap-2 pt-0.5">
                                                                        <a
                                                                            href={displayUrl}
                                                                            target="_blank"
                                                                            rel="noreferrer"
                                                                            className="inline-flex items-center gap-1 rounded bg-white/5 px-2 py-1 text-[10px] text-white/80 hover:bg-white/10"
                                                                        >
                                                                            <Maximize2 size={10} /> {t('打开', 'Open')}
                                                                        </a>
                                                                        <button
                                                                            type="button"
                                                                            onClick={() => void copyEntityDetailUrl(row.url, label)}
                                                                            className="inline-flex items-center gap-1 rounded bg-white/5 px-2 py-1 text-[10px] text-white/80 hover:bg-white/10"
                                                                        >
                                                                            <Copy size={10} /> {t('复制', 'Copy')}
                                                                        </button>
                                                                    </div>
                                                                </div>
                                                            );
                                                        })}
                                                    </div>
                                                ) : (
                                                    <div className="text-[11px] leading-relaxed text-white/35">
                                                        {t('四张分图还没保存。拆切后可以在这里打开或复制每一格。', 'The four cells are not saved yet. After the split, each one can be opened or copied here.')}
                                                    </div>
                                                )}
                                            </div>
                                        );
                                    })()}

                                    {/* Environment Details */}
                                    {viewingEntity.type === 'environment' && (
                                        <div className="space-y-4 p-4 bg-white/5 rounded-lg border border-white/5">
                                             <div className="space-y-1">
                                                <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('氛围', 'Atmosphere')}</h4>
                                                 <input 
                                                    value={viewingEntity.atmosphere || ''}
                                                    onChange={(e) => setViewingEntity(prev => ({ ...prev, atmosphere: e.target.value }))}
                                                    onBlur={(e) => handleFieldUpdate('atmosphere', e.target.value)}
                                                    className="w-full text-sm bg-transparent border-b border-white/10 hover:border-white/30 focus:border-primary p-2 outline-none transition-colors"
                                                    placeholder="Atmosphere (e.g. Dark, Cozy)"
                                                />
                                            </div>
                                             <div className="space-y-1">
                                                <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('视觉参数', 'Visual Params')}</h4>
                                                <textarea 
                                                    value={viewingEntity.visual_params || ''}
                                                    onChange={(e) => setViewingEntity(prev => ({ ...prev, visual_params: e.target.value }))}
                                                    onBlur={(e) => handleFieldUpdate('visual_params', e.target.value)}
                                                    className="w-full text-sm bg-transparent border border-transparent hover:border-white/10 focus:border-primary focus:bg-white/5 rounded p-2 outline-none h-24 resize-none"
                                                    placeholder="Visual parameters..."
                                                />
                                            </div>
                                             <div className="space-y-1">
                                                <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('叙事描述', 'Narrative Description')}</h4>
                                                <textarea 
                                                    value={stripMainEnvironmentDraftWrapper(viewingEntity.narrative_description || '')}
                                                    onChange={(e) => setViewingEntity(prev => ({ ...prev, narrative_description: e.target.value }))}
                                                    onBlur={(e) => handleFieldUpdate('narrative_description', e.target.value)}
                                                    className="w-full text-sm bg-transparent border border-transparent hover:border-white/10 focus:border-primary focus:bg-white/5 rounded p-2 outline-none h-24 resize-none"
                                                    placeholder="Detailed narrative (Description field)..."
                                                />
                                            </div>
                                        </div>
                                    )}

                                    {/* Appearance Details */}
                                    <div className="grid grid-cols-2 gap-4">
                                        <div className="space-y-1">
                                            <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('外观', 'Appearance')}</h4>
                                            <textarea 
                                                value={viewingEntity.appearance_cn || ''}
                                                onChange={(e) => setViewingEntity(prev => ({ ...prev, appearance_cn: e.target.value }))}
                                                onBlur={(e) => handleFieldUpdate('appearance_cn', e.target.value)}
                                                className="w-full text-sm bg-transparent border border-transparent hover:border-white/10 focus:border-primary focus:bg-white/5 rounded p-2 outline-none h-20 resize-none"
                                                placeholder="Appearance details..."
                                            />
                                        </div>
                                        <div className="space-y-1">
                                            <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('服装', 'Clothing')}</h4>
                                            <textarea 
                                                value={viewingEntity.clothing || ''}
                                                onChange={(e) => setViewingEntity(prev => ({ ...prev, clothing: e.target.value }))}
                                                onBlur={(e) => handleFieldUpdate('clothing', e.target.value)}
                                                className="w-full text-sm bg-transparent border border-transparent hover:border-white/10 focus:border-primary focus:bg-white/5 rounded p-2 outline-none h-20 resize-none"
                                                placeholder="Clothing details..."
                                            />
                                        </div>
                                    </div>
                                    
                                    {/* Technical / Prompt */}
                                    <div className="space-y-2">
                                        <h4 className="text-[10px] font-bold uppercase text-muted-foreground flex items-center gap-2">
                                            <Wand2 size={10} /> Generation Prompt
                                        </h4>
                                        <div className="grid grid-cols-1 gap-3">
                                            <div>
                                                <div className="text-[10px] font-bold uppercase text-muted-foreground mb-1">{t('中文提示词', 'Chinese Prompt')}</div>
                                                <textarea
                                                    value={stripMainEnvironmentDraftWrapper(viewingEntity.generation_prompt_cn || '')}
                                                    onChange={(e) => setViewingEntity(prev => ({ ...prev, generation_prompt_cn: e.target.value }))}
                                                    onBlur={(e) => handleFieldUpdate('generation_prompt_cn', e.target.value)}
                                                    className="w-full p-3 bg-black/20 rounded-lg border border-white/5 text-xs font-mono text-white/70 focus:text-white/90 focus:border-primary outline-none min-h-[270px] resize-y"
                                                    placeholder={t('输入中文生图提示词...', 'Enter Chinese generation prompt...')}
                                                />
                                            </div>
                                        </div>
                                    </div>

                                    {/* Action Characteristics */}
                                    <div className="space-y-1">
                                        <h4 className="text-[10px] font-bold uppercase text-muted-foreground flex items-center gap-2">
                                            <Clapperboard size={10} /> Action Characteristics
                                        </h4>
                                        <textarea 
                                            value={viewingEntity.action_characteristics || ''}
                                            onChange={(e) => setViewingEntity(prev => ({ ...prev, action_characteristics: e.target.value }))}
                                            onBlur={(e) => handleFieldUpdate('action_characteristics', e.target.value)}
                                            className="w-full text-sm p-3 bg-white/5 rounded-lg border border-white/5 hover:border-white/10 focus:border-primary outline-none resize-y min-h-[60px]"
                                            placeholder="Action characteristics..."
                                        />
                                    </div>

                                    {/* Anchor Description */}
                                    <div className="space-y-1">
                                        <h4 className="text-[10px] font-bold uppercase text-muted-foreground flex items-center gap-2">
                                            <LinkIcon size={10} /> Anchor Description
                                        </h4>
                                        <textarea 
                                            value={viewingEntity.anchor_description || ''}
                                            onChange={(e) => setViewingEntity(prev => ({ ...prev, anchor_description: e.target.value }))}
                                            onBlur={(e) => handleFieldUpdate('anchor_description', e.target.value)}
                                            className="w-full text-sm p-3 bg-white/5 rounded-lg border border-white/5 font-mono text-xs hover:border-white/10 focus:border-primary outline-none resize-y min-h-[60px]"
                                            placeholder="Anchor description..."
                                        />
                                    </div>

                                    {/* Dependency Strategy */}
                                    {(() => {
                                        const strategy = viewingEntity.dependency_strategy && typeof viewingEntity.dependency_strategy === 'object'
                                            ? viewingEntity.dependency_strategy
                                            : {};
                                        const strategyTypeText = toRenderableText(strategy.type);
                                        const strategyLogicText = toRenderableText(strategy.logic);

                                        if (!strategyTypeText && !strategyLogicText) {
                                            return null;
                                        }

                                        return (
                                            <div className="space-y-1 pt-2 border-t border-white/5">
                                                <h4 className="text-[10px] font-bold uppercase text-muted-foreground flex items-center gap-2">
                                                    <Settings2 size={10} /> Dependency Strategy
                                                </h4>
                                                <div className="bg-white/5 rounded-lg border border-white/5 p-3 text-xs space-y-1">
                                                    {strategyTypeText && (
                                                        <div className="flex gap-2">
                                                            <span className="text-muted-foreground">{t('类型：', 'Type:')}</span>
                                                            <span className="font-bold text-primary">{strategyTypeText}</span>
                                                        </div>
                                                    )}
                                                    {strategyLogicText && (
                                                        <div className="flex gap-2 flex-col sm:flex-row sm:items-baseline">
                                                            <span className="text-muted-foreground whitespace-nowrap">{t('逻辑：', 'Logic:')}</span>
                                                            <span className="text-white/80 italic">{strategyLogicText}</span>
                                                        </div>
                                                    )}
                                                </div>
                                            </div>
                                        );
                                    })()}

                                    {/* Visual Dependencies (Editable) */}
                                    <div className="space-y-2 pt-2 border-t border-white/5">
                                         <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('资产参考', 'Asset References')}</h4>
                                         <p className="text-[10px] text-white/40 mb-1">{t('添加主体名称后，生成该主体时会自动引用其图片。', 'Add entity names to use their images as reference when generating this entity.')}</p>
                                         {isGridCropDerivedEntity(viewingEntity) && (() => {
                                             const cell = derivedCellReference(viewingEntity, allEntities);
                                             if (!cell?.url) return null;
                                             const displayUrl = getFullUrl(cell.url);
                                             const label = `${t('依赖分图', 'Cell reference')} ${cell.position}${cell.degree != null ? ` ${cell.degree}°` : ''}`;
                                             return (
                                                 <div className="mb-2 rounded border border-white/5 bg-black/30 p-2 space-y-1">
                                                     <div className="text-[10px] font-bold text-muted-foreground">{label}</div>
                                                     <div className="text-[11px] font-mono text-white/75 break-all select-all">{displayUrl}</div>
                                                     <div className="flex flex-wrap gap-2">
                                                         <a href={displayUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded bg-white/5 px-2 py-1 text-[10px] text-white/80 hover:bg-white/10">
                                                             <Maximize2 size={10} /> {t('打开', 'Open')}
                                                         </a>
                                                         <button type="button" onClick={() => void copyEntityDetailUrl(cell.url, label)} className="inline-flex items-center gap-1 rounded bg-white/5 px-2 py-1 text-[10px] text-white/80 hover:bg-white/10">
                                                             <Copy size={10} /> {t('复制', 'Copy')}
                                                         </button>
                                                     </div>
                                                 </div>
                                             );
                                         })()}
                                         <div className="bg-black/20 p-3 rounded-lg border border-white/5">
                                             <div className="flex flex-wrap gap-2 mb-2">
                                                 {parseVisualDependencies(viewingEntity.visual_dependencies).map((dep, i) => (
                                                     <div key={i} className="px-2 py-1 bg-primary/20 text-primary border border-primary/20 rounded text-xs flex items-center gap-2 group">
                                                         <span className="font-bold">{typeof dep === 'string' ? dep : JSON.stringify(dep)}</span>
                                                         <button 
                                                            onClick={() => {
                                                                 const current = parseVisualDependencies(viewingEntity.visual_dependencies);
                                                                 const newDeps = current.filter(d => d !== dep);
                                                                 handleFieldUpdate('visual_dependencies', newDeps);
                                                            }} 
                                                            className="hover:text-white opacity-50 group-hover:opacity-100"
                                                        >
                                                            <X size={10}/>
                                                        </button>
                                                     </div>
                                                 ))}
                                             </div>
                                             
                                             <div className="relative flex items-center gap-2">
                                                 <input 
                                                     type="text" 
                                                     placeholder="Type Entity Name & Enter..." 
                                                     className="w-full bg-transparent text-xs outline-none text-white/90 placeholder:text-white/20"
                                                     id="dep-input"
                                                     onKeyDown={(e) => {
                                                         if (e.key === 'Enter') {
                                                             const val = e.currentTarget.value.trim();
                                                             if(val) {
                                                                const check = canAddVisualDependencyToken(val, viewingEntity);
                                                                if (!check.ok) {
                                                                    if (check.reason === 'self') {
                                                                        showSubjectNotification(t('不能将当前主体自身添加为依赖。', 'Cannot add the current subject itself as a dependency.'), 'warning');
                                                                    }
                                                                    return;
                                                                }
                                                                const current = parseVisualDependencies(viewingEntity.visual_dependencies);
                                                                if(!current.includes(val)) {
                                                                     handleFieldUpdate('visual_dependencies', [...current, val]);
                                                                }
                                                                e.currentTarget.value = '';
                                                             }
                                                         }
                                                     }}
                                                 />
                                                 <Plus className="w-3 h-3 text-muted-foreground cursor-pointer hover:text-white" onClick={() => {
                                                     const input = document.getElementById('dep-input');
                                                     if (!input) return;
                                                     const val = input.value.trim();
                                                     if (val) {
                                                         const check = canAddVisualDependencyToken(val, viewingEntity);
                                                         if (!check.ok) {
                                                             if (check.reason === 'self') {
                                                                 showSubjectNotification(t('不能将当前主体自身添加为依赖。', 'Cannot add the current subject itself as a dependency.'), 'warning');
                                                             }
                                                             return;
                                                         }
                                                         const current = parseVisualDependencies(viewingEntity.visual_dependencies);
                                                         if(!current.includes(val)) {
                                                             handleFieldUpdate('visual_dependencies', [...current, val]);
                                                         }
                                                         input.value = '';
                                                     }
                                                 }}/>
                                             </div>
                                         </div>
                                    </div>

                                    {/* Create Mode Actions */}
                                    {viewingEntity.id === 'new' && (
                                        <div className="mt-8 pt-4 border-t border-white/10 flex justify-end gap-3 sticky bottom-0 bg-[#1e1e1e] pb-2 z-10">
                                            <button 
                                                onClick={() => { setViewingEntity(null); setRefImage(null); }}
                                                className="px-4 py-2 rounded-lg font-bold text-xs text-muted-foreground hover:bg-white/10 transition-colors uppercase"
                                            >
                                                {t('取消', 'Cancel')}
                                            </button>
                                            <button 
                                                onClick={handleCommitCreate}
                                                className="px-6 py-2 rounded-lg font-bold text-xs bg-primary text-black hover:brightness-110 flex items-center gap-2 uppercase tracking-wide shadow-lg shadow-primary/20 transition-all active:scale-95"
                                            >
                                                <Plus size={14} strokeWidth={3} /> {t('创建主体', 'Create Subject')}
                                            </button>
                                        </div>
                                    )}

                                    {/* Attributes Display - Show ALL fields except the ones already shown above */
                                    (() => {
                                        const hiddenFields = ['id', 'project_id', 'image_url', 'video_url', 'audio_url', 'created_at', 'updated_at', 'name', 'name_en', 'description', 
                                            'author_id', 'role', 'archetype', 'gender', 'appearance_cn', 'clothing', 'generation_prompt_cn', 'generation_prompt_en', 'visual_dependencies', 'type', 'project', 'dependency_strategy', 'action_characteristics', 'anchor_description', 'custom_attributes'];
                                        hiddenFields.push('reference_image_urls', 'reference_video_urls', 'reference_audio_urls', 'quad_cell_images');
                                        hiddenFields.push('source_image_urls', 'source_images_overridden', 'promo_source_attached');
                                        
                                        // Flatten custom_attributes into the view if they exist
                                        let mergedSource = { ...viewingEntity };
                                        if (viewingEntity.custom_attributes && typeof viewingEntity.custom_attributes === 'object') {
                                            mergedSource = { ...viewingEntity.custom_attributes, ...mergedSource };
                                        }

                                        // Merge known extra fields with potentially new ones, excluding standard
                                        const extraFields = Object.entries(mergedSource).filter(([key, val]) => 
                                            !hiddenFields.includes(key) && 
                                            val !== null && 
                                            val !== undefined
                                        );

                                        return (
                                            <div className="space-y-2 pt-4 border-t border-white/5">
                                                <div className="flex justify-between items-center">
                                                    <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('其他属性', 'Other Attributes')}</h4>
                                                    <button 
                                                        onClick={async () => {
                                                            const key = await promptUiMessage("Enter new attribute name:", {
                                                                title: 'Add Attribute',
                                                                confirmText: 'Add',
                                                                cancelText: 'Cancel',
                                                                placeholder: 'attribute_key',
                                                            });
                                                            if (key && !viewingEntity[key] && !hiddenFields.includes(key)) {
                                                                setViewingEntity(prev => ({...prev, [key]: "New Value"}));
                                                                // Auto save? Maybe wait for value edit.
                                                            }
                                                        }}
                                                        className="text-[10px] bg-white/10 hover:bg-white/20 px-2 py-1 rounded text-white"
                                                    >
                                                        + Add
                                                    </button>
                                                </div>
                                                <div className="grid grid-cols-1 gap-2">
                                                    {extraFields.map(([key, value]) => (
                                                        <div key={key} className="p-3 bg-white/5 rounded-lg text-xs space-y-1 group relative">
                                                            <div className="flex justify-between">
                                                                <span className="opacity-50 font-mono uppercase text-[10px] break-all">{key.replace(/_/g, ' ')}</span>
                                                                <button 
                                                                    onClick={async () => {
                                                                        if(!await confirmUiMessage(`Delete attribute ${key}?`)) return;
                                                                        const updated = { ...viewingEntity };
                                                                        delete updated[key];
                                                                        setViewingEntity(updated);
                                                                        setEntities(prev => prev.map(ent => String(ent.id) === String(updated.id) ? updated : ent));
                                                                        setAllEntities(prev => prev.map(ent => String(ent.id) === String(updated.id) ? updated : ent));
                                                                        // For API, we might need to send null or special flag if backend handles it, 
                                                                        // but typically PUT replaces. If PATCH, we might need to set to null.
                                                                        // Assuming partial update, set to null to delete? Or backend ignores missing?
                                                                        // If backend is SQLModel/Pydantic with extra=ignore, it might persist.
                                                                        // Let's assume we send null to clear.
                                                                        updateEntity(updated.id, { [key]: null }); 
                                                                    }}
                                                                    className="opacity-0 group-hover:opacity-100 text-red-500 hover:text-red-400 p-1"
                                                                >
                                                                    <Trash2 size={12} />
                                                                </button>
                                                            </div>
                                                            <textarea
                                                                value={typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value)}
                                                                onChange={(e) => {
                                                                    setViewingEntity(prev => ({ ...prev, [key]: e.target.value }));
                                                                }}
                                                                onBlur={(e) => {
                                                                    let val = e.target.value;
                                                                    // Try to parse JSON if it looks like object
                                                                    if (val.trim().startsWith('{') || val.trim().startsWith('[')) {
                                                                        try { val = JSON.parse(val); } catch(err) {} 
                                                                    }
                                                                    const updated = { ...viewingEntity, [key]: val };
                                                                    setEntities(prev => prev.map(ent => String(ent.id) === String(updated.id) ? updated : ent));
                                                                    setAllEntities(prev => prev.map(ent => String(ent.id) === String(updated.id) ? updated : ent));
                                                                    updateEntity(updated.id, { [key]: val });
                                                                }}
                                                                className="w-full bg-transparent border-none focus:bg-black/20 focus:ring-1 focus:ring-primary rounded p-1 outline-none font-mono resize-y min-h-[40px]" 
                                                            />
                                                        </div>
                                                    ))}
                                                </div>
                                            </div>
                                        );
                                    })()}
                                        </div>
                                    )}

                                    {viewingEntityTab === 'video' && (
                                        <div className="space-y-4">
                                            {(() => {
                                                const cfg = ENTITY_MEDIA_REF_CONFIG.video;
                                                const currentVal = String(viewingEntity?.[cfg.field] || '').trim();
                                                return (
                                                    <div className="bg-black/20 p-3 rounded-lg border border-white/5 space-y-3">
                                                        <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('视频参考', 'Video Reference')}</h4>
                                                        {currentVal ? (
                                                            <>
                                                                <video
                                                                    key={`${currentVal}:${mediaReloadTick}`}
                                                                    src={getSafeMediaUrl(getFullUrl(currentVal))}
                                                                    controls
                                                                    className="w-full rounded bg-black/40 max-h-56"
                                                                    preload="metadata"
                                                                />
                                                                <div className="flex items-center gap-2">
                                                                    <a
                                                                        href={getFullUrl(currentVal)}
                                                                        target="_blank"
                                                                        rel="noreferrer"
                                                                        className="flex-1 text-[10px] text-white/60 truncate hover:text-white"
                                                                        title={currentVal}
                                                                    >
                                                                        {currentVal}
                                                                    </a>
                                                                    <button
                                                                        type="button"
                                                                        onClick={() => handleFieldUpdate(cfg.field, null)}
                                                                        className="px-2 py-1 rounded text-[10px] font-bold bg-red-500/15 hover:bg-red-500/25 text-red-100 flex-shrink-0"
                                                                    >
                                                                        {t('清除', 'Clear')}
                                                                    </button>
                                                                </div>
                                                            </>
                                                        ) : (
                                                            <div className="text-xs text-muted-foreground">{cfg.empty}</div>
                                                        )}
                                                        <div className="flex flex-wrap gap-2 items-center pt-1 border-t border-white/5">
                                                            <input
                                                                key="video-ref-input"
                                                                type="text"
                                                                defaultValue=""
                                                                onKeyDown={(e) => {
                                                                    if (e.key !== 'Enter') return;
                                                                    e.preventDefault();
                                                                    const v = e.currentTarget.value.trim();
                                                                    if (v) handleFieldUpdate(cfg.field, v);
                                                                    e.currentTarget.value = '';
                                                                }}
                                                                placeholder={cfg.placeholder}
                                                                className="flex-1 min-w-[160px] bg-black/40 border border-white/10 rounded px-2 py-1.5 text-xs text-white focus:border-primary/50 outline-none"
                                                            />
                                                            <button
                                                                type="button"
                                                                onClick={() => handlePickEntityMediaRefFromLibrary('video')}
                                                                className="px-2 py-1.5 rounded text-xs font-bold bg-white/10 hover:bg-white/20 text-white inline-flex items-center gap-1"
                                                            >
                                                                <FolderOpen size={12} /> {t('素材库', 'Library')}
                                                            </button>
                                                            <label className="px-2 py-1.5 rounded text-xs font-bold bg-white/10 hover:bg-white/20 text-white inline-flex items-center gap-1 cursor-pointer">
                                                                <Upload size={12} /> {entityMediaRefUploading ? t('上传中...', 'Uploading...') : t('上传', 'Upload')}
                                                                <input
                                                                    type="file"
                                                                    accept={cfg.accept}
                                                                    className="hidden"
                                                                    disabled={entityMediaRefUploading}
                                                                    onChange={(e) => {
                                                                        const file = e.target.files?.[0] || null;
                                                                        if (file) void handleUploadEntityMediaRef('video', file);
                                                                        e.target.value = '';
                                                                    }}
                                                                />
                                                            </label>
                                                        </div>
                                                        {renderEntityRefAudioGenerationPanel('video')}
                                                    </div>
                                                );
                                            })()}
                                        </div>
                                    )}

                                    {viewingEntityTab === 'audio' && (
                                        <div className="space-y-4">
                                            {(() => {
                                                const cfg = ENTITY_MEDIA_REF_CONFIG.audio;
                                                const currentVal = String(viewingEntity?.[cfg.field] || '').trim();
                                                return (
                                                    <div className="bg-black/20 p-3 rounded-lg border border-white/5 space-y-3">
                                                        <h4 className="text-[10px] font-bold uppercase text-muted-foreground">{t('音频参考', 'Audio Reference')}</h4>
                                                        {currentVal ? (
                                                            <>
                                                                <SafeAudio
                                                                    src={currentVal}
                                                                    controls
                                                                    className="w-full"
                                                                    fallback={<div className="text-xs text-muted-foreground">{t('音频预览不可用', 'Audio preview unavailable')}</div>}
                                                                />
                                                                <div className="flex items-center gap-2">
                                                                    <a
                                                                        href={getFullUrl(currentVal)}
                                                                        target="_blank"
                                                                        rel="noreferrer"
                                                                        className="flex-1 text-[10px] text-white/60 truncate hover:text-white"
                                                                        title={currentVal}
                                                                    >
                                                                        {currentVal}
                                                                    </a>
                                                                    <button
                                                                        type="button"
                                                                        onClick={() => handleFieldUpdate(cfg.field, null)}
                                                                        className="px-2 py-1 rounded text-[10px] font-bold bg-red-500/15 hover:bg-red-500/25 text-red-100 flex-shrink-0"
                                                                    >
                                                                        {t('清除', 'Clear')}
                                                                    </button>
                                                                </div>
                                                            </>
                                                        ) : (
                                                            <div className="text-xs text-muted-foreground">{cfg.empty}</div>
                                                        )}
                                                        <div className="flex flex-wrap gap-2 items-center pt-1 border-t border-white/5">
                                                            <input
                                                                key="audio-ref-input"
                                                                type="text"
                                                                defaultValue=""
                                                                onKeyDown={(e) => {
                                                                    if (e.key !== 'Enter') return;
                                                                    e.preventDefault();
                                                                    const v = e.currentTarget.value.trim();
                                                                    if (v) handleFieldUpdate(cfg.field, v);
                                                                    e.currentTarget.value = '';
                                                                }}
                                                                placeholder={cfg.placeholder}
                                                                className="flex-1 min-w-[160px] bg-black/40 border border-white/10 rounded px-2 py-1.5 text-xs text-white focus:border-primary/50 outline-none"
                                                            />
                                                            <button
                                                                type="button"
                                                                onClick={() => handlePickEntityMediaRefFromLibrary('audio')}
                                                                className="px-2 py-1.5 rounded text-xs font-bold bg-white/10 hover:bg-white/20 text-white inline-flex items-center gap-1"
                                                            >
                                                                <FolderOpen size={12} /> {t('素材库', 'Library')}
                                                            </button>
                                                            <label className="px-2 py-1.5 rounded text-xs font-bold bg-white/10 hover:bg-white/20 text-white inline-flex items-center gap-1 cursor-pointer">
                                                                <Upload size={12} /> {entityMediaRefUploading ? t('上传中...', 'Uploading...') : t('上传', 'Upload')}
                                                                <input
                                                                    type="file"
                                                                    accept={cfg.accept}
                                                                    className="hidden"
                                                                    disabled={entityMediaRefUploading}
                                                                    onChange={(e) => {
                                                                        const file = e.target.files?.[0] || null;
                                                                        if (file) void handleUploadEntityMediaRef('audio', file);
                                                                        e.target.value = '';
                                                                    }}
                                                                />
                                                            </label>
                                                        </div>
                                                        {renderEntityRefAudioGenerationPanel('audio')}
                                                    </div>
                                                );
                                            })()}
                                        </div>
                                    )}

                                    {viewingEntityTab === 'generate' && (
                                        <div className="space-y-6">
                                            {isGridCropDerivedEntity(viewingEntity) && (
                                                <div className="rounded-lg border border-white/10 bg-black/20 p-3 space-y-2">
                                                    <div className="text-[10px] uppercase font-bold tracking-wider text-muted-foreground">{t('宫格生图方式', 'Grid image mode')}</div>
                                                    <div className="flex gap-2">
                                                        <button
                                                            type="button"
                                                            onClick={() => setDerivedImageGenMode('crop')}
                                                            className={`flex-1 rounded-md px-3 py-2 text-xs font-bold border ${derivedImageGenMode === 'crop' ? 'bg-primary/20 text-primary border-primary/50' : 'bg-black/40 text-white/70 border-white/10 hover:bg-white/10'}`}
                                                        >
                                                            {t('裁剪宫格', 'Crop cell')}
                                                        </button>
                                                        <button
                                                            type="button"
                                                            onClick={() => setDerivedImageGenMode('regen')}
                                                            className={`flex-1 rounded-md px-3 py-2 text-xs font-bold border ${derivedImageGenMode === 'regen' ? 'bg-primary/20 text-primary border-primary/50' : 'bg-black/40 text-white/70 border-white/10 hover:bg-white/10'}`}
                                                        >
                                                            {t('重生修正', 'Regen from cell')}
                                                        </button>
                                                    </div>
                                                    <p className="text-[11px] leading-relaxed text-white/60">
                                                        {derivedImageGenMode === 'regen'
                                                            ? t('下面是提交给生图模型的重生修正提示词，可直接修改。离开输入框或点保存后写入该衍生环境，裁剪宫格仍用原来的资产提示词。', 'The text below is the regen prompt sent to the image model. Edit it, then leave the field or click Save. Crop mode still uses the original asset prompt.')
                                                            : t('用已保存的对应宫格做一致性检查。没有这张图就重新裁剪并保存。要改的做局部修改，不用改的直接提质重生。', 'Check the saved matching cell. If that file is missing, crop and save it again. Edit locally when a change is required; otherwise enhance the cell.')}
                                                    </p>
                                                    {renderDerivedGridRegenEditor(viewingEntity, viewingGridRegenPlan)}
                                                </div>
                                            )}
                                            {/* Technical / Prompt */}
                                            <div className="space-y-2">
                                                <div className="grid grid-cols-1 gap-3">
                                                    <div>
                                                        <div className="text-[10px] font-bold uppercase text-muted-foreground mb-1">{t('中文提示词', 'Chinese Prompt')}</div>
                                                        <textarea
                                                            value={stripMainEnvironmentDraftWrapper(viewingEntity.generation_prompt_cn || '')}
                                                            onChange={(e) => setViewingEntity(prev => ({ ...prev, generation_prompt_cn: e.target.value }))}
                                                            onBlur={(e) => handleFieldUpdate('generation_prompt_cn', e.target.value)}
                                                            className="w-full p-3 bg-black/20 rounded-lg border border-white/5 text-xs font-mono text-white/70 focus:text-white/90 focus:border-primary outline-none min-h-[270px] resize-y"
                                                            placeholder={t('输入中文生图提示词...', 'Enter Chinese generation prompt...')}
                                                        />
                                                    </div>
                                                </div>
                                            </div>

                                            {/* Fast Generate Section */}
                                    {viewingEntity.id !== 'new' && (
                                        <div className="space-y-4 pt-4 border-t border-white/5">
                                            {renderMaterialSourceImages(viewingEntity)}
                                            {/* Auto-detected Visual Dependencies */}
                                            {parseVisualDependencies(viewingEntity?.visual_dependencies).length > 0 && (
                                                <div className="relative">
                                                    <label className="text-[10px] uppercase font-bold text-muted-foreground mb-1 block">{t('资产参考', 'Asset References')}</label>
                                                    <div className="flex gap-2 overflow-x-auto pb-2 custom-scrollbar">
                                                        {parseVisualDependencies(viewingEntity.visual_dependencies).map((dep, idx) => {
                                                            const depEntity = resolveDependencyEntity(dep, allEntities, viewingEntity?.episode_id, dependencyEpisodeNumberOf(episodes));
                                                            const depImageUrl = derivedDependencyImageUrl(viewingEntity, depEntity, allEntities);
                                                            const depExcluded = isVisualDepExcluded(dep);
                                                            const depSourceInfo = getDependencySourceInfo(depEntity, viewingEntity, dep);

                                                            return (
                                                                <div
                                                                    key={idx}
                                                                    tabIndex={0}
                                                                    className={`flex-shrink-0 w-28 bg-black/40 border rounded-lg p-1.5 flex flex-col gap-0.5 relative isolate group outline-none focus:border-primary/50 ${depExcluded ? 'border-white/5 opacity-55' : 'border-white/10'}`}
                                                                    title={depExcluded
                                                                        ? t('已取消本次参考，点击恢复', 'Cancelled for this generation; click to restore')
                                                                        : (depSourceInfo?.fullTitle
                                                                            || (depImageUrl ? t('单击/双击图片可显示复用或仅参考选项', 'Click or double-click the image to show reuse / reference-only options') : undefined))}
                                                                >
                                                                    <button
                                                                        type="button"
                                                                        title={depExcluded ? t('恢复参考', 'Restore reference') : t('取消参考', 'Cancel reference')}
                                                                        onClick={(e) => {
                                                                            e.preventDefault();
                                                                            e.stopPropagation();
                                                                            toggleVisualDepExcluded(dep, depEntity);
                                                                        }}
                                                                        className={`absolute -top-1.5 -right-1.5 z-30 h-5 w-5 rounded-full border flex items-center justify-center shadow-sm ${depExcluded ? 'bg-emerald-500/90 border-emerald-300/40 text-black' : 'bg-black/80 border-white/20 text-white/80 hover:text-white hover:bg-red-500/80'}`}
                                                                    >
                                                                        {depExcluded ? <RotateCcw size={10} /> : <X size={10} />}
                                                                    </button>
                                                                    <div className={`relative aspect-square bg-black rounded overflow-hidden z-0 ${depExcluded ? 'grayscale' : ''}`}>
                                                                         {depImageUrl ? (
                                                                             <button
                                                                                 type="button"
                                                                                 title={t('查看大图', 'View large image')}
                                                                                 onClick={(e) => {
                                                                                     e.preventDefault();
                                                                                     e.stopPropagation();
                                                                                     openAssetRefPreview(depImageUrl, depEntity?.name || dep);
                                                                                 }}
                                                                                 className="absolute inset-0 z-0 cursor-zoom-in"
                                                                             >
                                                                                 <SafeImage src={depImageUrl} alt={dep} className="w-full h-full object-cover" {...getSubjectImageRetryProps(depEntity.id, depImageUrl)} />
                                                                             </button>
                                                                         ) : (
                                                                             <div className="w-full h-full flex items-center justify-center bg-white/5">
                                                                                 <ImageIcon className="w-4 h-4 opacity-40" />
                                                                             </div>
                                                                         )}
                                                                         {depExcluded ? (
                                                                             <div className="absolute inset-0 z-20 bg-black/70 flex items-center justify-center rounded">
                                                                                 <span className="text-[9px] font-bold text-white/80 px-1 text-center">{t('已取消', 'Cancelled')}</span>
                                                                             </div>
                                                                         ) : (
                                                                         <div className="absolute inset-0 z-20 bg-black/80 opacity-0 pointer-events-none group-hover:opacity-100 group-focus-within:opacity-100 flex flex-col gap-1 items-center justify-center transition-opacity rounded p-1">
                                                                             {depImageUrl ? (
                                                                                 <div className="pointer-events-auto flex w-full flex-col gap-1">
                                                                                     <button
                                                                                         type="button"
                                                                                         title={t('查看大图', 'View large image')}
                                                                                         onClick={(e) => {
                                                                                             e.preventDefault();
                                                                                             e.stopPropagation();
                                                                                             openAssetRefPreview(depImageUrl, depEntity?.name || dep);
                                                                                         }}
                                                                                         className="relative z-10 w-full text-[10px] py-1 bg-white/15 hover:bg-white/25 text-white border border-white/15 rounded font-bold inline-flex items-center justify-center gap-1"
                                                                                     >
                                                                                         <Maximize2 size={10} /> {t('查看大图', 'View')}
                                                                                     </button>
                                                                                     <button
                                                                                         type="button"
                                                                                         title={t('同时更新图片与锚点并退出', 'Reuse asset and exit')}
                                                                                         disabled={assetReuseBusy || viewingEntityImageLocked || String(depEntity?.id || '') === String(viewingEntity?.id || '')}
                                                                                         onClick={async (e) => {
                                                                                             e.preventDefault();
                                                                                             e.stopPropagation();
                                                                                             if (!depImageUrl || assetReuseBusy) return;
                                                                                             if (String(depEntity?.id || '') === String(viewingEntity?.id || '')) {
                                                                                                 showSubjectNotification(t('不能选择当前主体自身作为依赖/复用源。', 'Cannot select the current subject itself as a dependency or reuse source.'), 'warning');
                                                                                                 return;
                                                                                             }
                                                                                             setAssetReuseBusy(true);
                                                                                             try {
                                                                                                 const updated = await updateEntityImage(depImageUrl, false, viewingEntity, {
                                                                                                     skipAnalyze: true,
                                                                                                     notify: true,
                                                                                                     extraFields: { anchor_description: depEntity.anchor_description },
                                                                                                 });
                                                                                                 if (updated) setViewingEntity(null);
                                                                                             } finally {
                                                                                                 setAssetReuseBusy(false);
                                                                                             }
                                                                                         }}
                                                                                         className="relative z-10 w-full text-[10px] py-1 bg-primary hover:bg-primary/80 border-transparent rounded text-black font-bold disabled:opacity-50 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1"
                                                                                     >
                                                                                         {assetReuseBusy ? <Loader2 className="animate-spin" size={10} /> : null}
                                                                                         {assetReuseBusy ? t('复用中...', 'Reusing...') : t('复用资产', 'Reuse Asset')}
                                                                                     </button>
                                                                                     <button
                                                                                         type="button"
                                                                                         title={t('仅作为生图参考图，不覆盖当前图片与锚点', 'Use as generation reference only; do not overwrite image or anchor')}
                                                                                         disabled={assetReuseBusy || String(depEntity?.id || '') === String(viewingEntity?.id || '')}
                                                                                         onClick={(e) => {
                                                                                             e.preventDefault();
                                                                                             e.stopPropagation();
                                                                                             if (String(depEntity?.id || '') === String(viewingEntity?.id || '')) {
                                                                                                 showSubjectNotification(t('不能选择当前主体自身作为参考图。', 'Cannot select the current subject itself as a reference image.'), 'warning');
                                                                                                 return;
                                                                                             }
                                                                                             setExcludedVisualDepKeys((prev) => prev.filter((item) => item !== getVisualDepKey(dep)));
                                                                                             const sourceInfo = getDependencySourceInfo(depEntity, viewingEntity, dep);
                                                                                             setRefImage({
                                                                                                 url: depImageUrl,
                                                                                                 entity_id: depEntity.id,
                                                                                                 original_name: depEntity.name,
                                                                                                 name: depEntity.name,
                                                                                                 episode_id: depEntity.episode_id,
                                                                                                 episode_label: sourceInfo?.episodeLabel,
                                                                                                 entity_type: depEntity.type,
                                                                                                 type_label: sourceInfo?.typeLabel,
                                                                                                 auto_matched: sourceInfo?.isAutoMatched,
                                                                                                 cross_episode: sourceInfo?.isCrossEpisode,
                                                                                             });
                                                                                         }}
                                                                                         className="relative z-10 w-full text-[10px] py-1 bg-secondary hover:bg-secondary/80 text-secondary-foreground border border-border rounded font-bold disabled:opacity-50"
                                                                                     >
                                                                                         {t('仅参考', 'Reference Only')}
                                                                                     </button>
                                                                                     <button
                                                                                         type="button"
                                                                                         title={t('取消本次参考，生图时不提交该实体图片', 'Cancel this reference for generation')}
                                                                                         disabled={assetReuseBusy}
                                                                                         onClick={(e) => {
                                                                                             e.preventDefault();
                                                                                             e.stopPropagation();
                                                                                             toggleVisualDepExcluded(dep, depEntity);
                                                                                         }}
                                                                                         className="relative z-10 w-full text-[10px] py-1 bg-white/10 hover:bg-red-500/30 text-white/90 border border-white/15 rounded font-bold disabled:opacity-50"
                                                                                     >
                                                                                         {t('取消参考', 'Cancel Ref')}
                                                                                     </button>
                                                                                 </div>
                                                                             ) : (
                                                                                 <div className="pointer-events-auto flex flex-col gap-1 items-center w-full px-0.5">
                                                                                     <div className="text-[10px] text-muted-foreground">{t('无图', 'No Image')}</div>
                                                                                     <button
                                                                                         type="button"
                                                                                         title={t('取消本次参考', 'Cancel this reference')}
                                                                                         onClick={(e) => {
                                                                                             e.preventDefault();
                                                                                             e.stopPropagation();
                                                                                             toggleVisualDepExcluded(dep, depEntity);
                                                                                         }}
                                                                                         className="relative z-10 w-full text-[10px] py-1 bg-white/10 hover:bg-red-500/30 text-white/90 border border-white/15 rounded font-bold"
                                                                                     >
                                                                                         {t('取消参考', 'Cancel Ref')}
                                                                                     </button>
                                                                                 </div>
                                                                             )}
                                                                         </div>
                                                                         )}
                                                                    </div>
                                                                    <div className={`text-[10px] truncate font-bold px-0.5 ${depExcluded ? 'text-white/40 line-through' : 'text-white'}`} title={depSourceInfo?.fullTitle || dep}>
                                                                        {depEntity ? depEntity.name : dep}
                                                                    </div>
                                                                    {(() => {
                                                                        const cell = derivedCellReference(viewingEntity, allEntities);
                                                                        if (!cell?.url || cell.url !== depImageUrl) return null;
                                                                        return (
                                                                            <div className="text-[8px] text-sky-200/80 px-0.5 truncate" title={cell.url}>
                                                                                {`${t('分图', 'Cell')} ${cell.position}${cell.degree != null ? `${cell.degree}°` : ''}`}
                                                                            </div>
                                                                        );
                                                                    })()}
                                                                    {renderDependencySourceCaption(depEntity, viewingEntity, dep, { excluded: depExcluded })}
                                                                    {depExcluded ? (
                                                                        <div className="text-[8px] text-amber-300/80 px-0.5">{t('本次不引用', 'Skipped now')}</div>
                                                                    ) : !depEntity ? (
                                                                        <div className="text-[8px] text-red-400 px-0.5">
                                                                            {entityListLoading ? t('加载中', 'Loading') : t('未找到', 'Not Found')}
                                                                        </div>
                                                                    ) : null}
                                                                </div>
                                                            );
                                                        })}
                                                    </div>
                                                </div>
                                            )}

                                            {/* Reference Image Select */}
                                            <div className="relative">
                                                     <label className="text-[10px] uppercase font-bold text-muted-foreground mb-1 block">{t('参考图（可选）', 'Ref Image (Optional)')}</label>

                                                     {!refImage ? (
                                                         <div className="flex gap-2 items-center">
                                                              <div className="flex-1 flex gap-2">
                                                                  <button
                                                                    onClick={() => setRefSelectionMode(refSelectionMode === 'assets' ? null : 'assets')}
                                                                    className={`p-2 rounded border border-white/10 text-xs font-bold hover:bg-white/10 flex items-center gap-1 ${refSelectionMode === 'assets' ? 'bg-primary/20 text-primary border-primary/50' : 'bg-black/40 text-muted-foreground'}`}
                                                                  >
                                                                      <FolderOpen size={14} /> Assets
                                                                  </button>
                                                                  <div className="relative overflow-hidden min-w-[6rem]">
                                                                      <button className="w-full p-2 bg-black/40 border border-white/10 rounded text-xs font-bold hover:bg-white/10 text-muted-foreground flex items-center gap-1 justify-center disabled:cursor-not-allowed" disabled={isUploadingRef}>
                                                                        {isUploadingRef ? <div className="w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin"></div> : <Upload size={14} />} {isUploadingRef ? t("上传中...", "Uploading...") : t("上传", "Upload")}
                                                                      </button>
                                                                      <input
                                                                        type="file"
                                                                        className="absolute inset-0 opacity-0 cursor-pointer disabled:cursor-not-allowed" disabled={isUploadingRef}
                                                                        accept="image/*"
                                                                        onChange={handleRefUpload}
                                                                      />
                                                                  </div>
                                                              </div>

                                                              <div className="w-1/3 relative">
                                                                  <input
                                                                      type="text"
                                                                      placeholder="URL..."
                                                                      onBlur={(e) => {
                                                                          if (e.target.value) setRefImage({ url: e.target.value, name: 'External URL', type: 'image' });
                                                                      }}
                                                                      onKeyDown={(e) => {
                                                                            if (e.key === 'Enter' && e.target.value) setRefImage({ url: e.target.value, name: 'External URL', type: 'image' });
                                                                      }}
                                                                      className="w-full bg-black/40 border border-white/10 rounded px-2 py-2 text-xs text-white focus:border-primary/50 outline-none"
                                                                  />
                                                              </div>
                                                         </div>
                                                     ) : (
                                                         <div className="flex gap-3 bg-black/40 border border-white/10 rounded-lg p-2 items-center relative group">
                                                             <div className="w-10 h-10 bg-black rounded overflow-hidden flex-shrink-0 border border-white/5">
                                                                 <SafeImage src={refImage.url} alt="ref" className="w-full h-full object-cover" />
                                                             </div>
                                                             <div className="flex-1 overflow-hidden">
                                                                 <div className="text-xs font-bold text-white truncate">{refImage.name || 'Reference Image'}</div>
                                                                 <div className="text-[10px] text-sky-200/90 truncate" title={[refImage.episode_label, refImage.type_label, refImage.name].filter(Boolean).join(' · ')}>
                                                                     {[
                                                                         refImage.episode_label || (refImage.episode_id ? getAssetEpisodeLabel(refImage) : ''),
                                                                         refImage.type_label || getEntityTypeShortLabel(refImage.entity_type || refImage.type),
                                                                     ].filter(Boolean).join(' · ') || t('已选参考图', 'Selected reference')}
                                                                 </div>
                                                                 <div className="text-[10px] text-muted-foreground flex gap-2 flex-wrap">
                                                                     {refImage.auto_matched || refImage.cross_episode ? (
                                                                         <span className="text-amber-300/85">
                                                                             {refImage.cross_episode
                                                                                 ? t('跨集自动匹配', 'Auto · other ep')
                                                                                 : t('自动匹配', 'Auto-matched')}
                                                                         </span>
                                                                     ) : null}
                                                                     <span>{refImage.dimensions || 'Unknown Size'}</span>
                                                                     {refImage.type && <span className="uppercase">{refImage.type}</span>}
                                                                 </div>
                                                             </div>
                                                             <button
                                                                 onClick={() => setRefImage(null)}
                                                                 className="p-1 hover:bg-white/10 rounded-md text-white/50 hover:text-white"
                                                             >
                                                                 <X size={14} />
                                                             </button>
                                                         </div>
                                                     )}

                                                     {refSelectionMode === 'assets' && !refImage && (
                                                         <div className="absolute bottom-full left-0 right-0 mb-2 z-10 bg-[#09090b] border border-white/10 rounded-xl shadow-2xl overflow-hidden flex flex-col">
                                                             <div className="p-2 border-b border-white/10 flex justify-between items-center bg-black/20">
                                                                 <span className="text-xs font-bold text-muted-foreground ml-2">{t('从素材库选择', 'Select from Assets')}</span>
                                                                 <button onClick={() => setRefSelectionMode(null)}><X size={14} className="text-white/50 hover:text-white"/></button>
                                                             </div>
                                                             <div className="p-3 space-y-3">
                                                                 <div className="grid grid-cols-3 gap-2">
                                                                     <select
                                                                         value={assetEpisodeFilter}
                                                                         onChange={(e) => setAssetEpisodeFilter(e.target.value)}
                                                                         className="bg-black/40 border border-white/10 rounded px-2 py-1.5 text-xs text-white focus:border-primary/50 outline-none"
                                                                     >
                                                                         <option value="all">{t('全部分集', 'All Episodes')}</option>
                                                                         {assetEpisodeOptions.map((item) => (
                                                                             <option key={item.value} value={item.value}>{item.label}</option>
                                                                         ))}
                                                                     </select>
                                                                     <select
                                                                         value={assetImageTypeFilter}
                                                                         onChange={(e) => setAssetImageTypeFilter(e.target.value)}
                                                                         className="bg-black/40 border border-white/10 rounded px-2 py-1.5 text-xs text-white focus:border-primary/50 outline-none"
                                                                     >
                                                                         {assetScopedImageTypeOptions.map((item) => (
                                                                             <option key={item.value} value={item.value}>{item.label}</option>
                                                                         ))}
                                                                     </select>
                                                                     <select
                                                                         value={assetNameFilter}
                                                                         onChange={(e) => setAssetNameFilter(e.target.value)}
                                                                         disabled={assetNameOptions.length === 0}
                                                                         className="bg-black/40 border border-white/10 rounded px-2 py-1.5 text-xs text-white focus:border-primary/50 outline-none disabled:opacity-50"
                                                                     >
                                                                         {assetNameOptions.length === 0 ? (
                                                                             <option value="">{t('暂无可选素材', 'No matching assets')}</option>
                                                                         ) : (
                                                                             assetNameOptions.map((item) => (
                                                                                 <option key={item.value} value={item.value}>{item.label}</option>
                                                                             ))
                                                                         )}
                                                                     </select>
                                                                 </div>
                                                                 {assetsLoading ? (
                                                                     <div className="py-6 text-center text-xs text-muted-foreground flex items-center justify-center gap-2">
                                                                         <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                                                         {t('素材加载中...', 'Loading assets...')}
                                                                     </div>
                                                                 ) : selectedLibraryAsset ? (
                                                                     <div className="flex gap-3 items-start">
                                                                         <div className="w-20 h-20 shrink-0 bg-black/40 rounded border border-white/10 overflow-hidden">
                                                                             <SafeImage src={selectedLibraryAsset.url} alt={getAssetDisplayName(selectedLibraryAsset)} className="w-full h-full object-cover" />
                                                                         </div>
                                                                         <div className="flex-1 min-w-0 space-y-1">
                                                                            <div className="text-xs font-semibold text-white break-words leading-snug" title={getAssetDisplayName(selectedLibraryAsset)}>{getAssetDisplayName(selectedLibraryAsset)}</div>
                                                                             <div className="text-[10px] text-muted-foreground">{t('分集：', 'Ep: ')}{getAssetEpisodeLabel(selectedLibraryAsset)}</div>
                                                                             <div className="text-[10px] text-muted-foreground">{t('类型：', 'Type: ')}{getAssetImageTypeLabel(getAssetImageType(selectedLibraryAsset) || '')}</div>
                                                                             <div className="flex gap-2 mt-1">
                                                                                 <button
                                                                                     type="button"
                                                                                     disabled={assetReuseBusy || viewingEntityImageLocked}
                                                                                     onClick={async () => {
                                                                                         if (assetReuseBusy) return;
                                                                                         setAssetReuseBusy(true);
                                                                                         try {
                                                                                             const depEntityId = getAssetEntityId(selectedLibraryAsset);
                                                                                             const depEntity = allEntities?.find(e => String(e.id) === String(depEntityId));
                                                                                             const updated = await updateEntityImage(selectedLibraryAsset.url, false, viewingEntity, {
                                                                                                 skipAnalyze: true,
                                                                                                 notify: true,
                                                                                                 extraFields: { anchor_description: depEntity?.anchor_description },
                                                                                             });
                                                                                             if (updated) {
                                                                                                 setRefSelectionMode(null);
                                                                                                 setViewingEntity(null);
                                                                                             }
                                                                                         } finally {
                                                                                             setAssetReuseBusy(false);
                                                                                         }
                                                                                     }}
                                                                                     className="px-2 py-1 rounded text-[10px] font-bold bg-primary/80 hover:bg-primary text-black disabled:opacity-50 disabled:cursor-not-allowed inline-flex items-center gap-1"
                                                                                 >
                                                                                     {assetReuseBusy ? <Loader2 className="animate-spin" size={10} /> : null}
                                                                                     {assetReuseBusy ? t('复用中...', 'Reusing...') : t('复用资产', 'Reuse Asset')}
                                                                                 </button>
                                                                                 <button
                                                                                     type="button"
                                                                                     disabled={assetReuseBusy}
                                                                                     title={t('仅作为生图参考图，不覆盖当前图片与锚点', 'Use as generation reference only; do not overwrite image or anchor')}
                                                                                     onClick={() => {
                                                                                         setRefImage(buildRefImageFromLibraryAsset(selectedLibraryAsset));
                                                                                         setRefSelectionMode(null);
                                                                                     }}
                                                                                     className="px-2 py-1 rounded text-[10px] font-bold bg-secondary hover:bg-secondary/80 text-secondary-foreground border border-border disabled:opacity-50"
                                                                                 >
                                                                                     {t('仅参考', 'Reference Only')}
                                                                                 </button>
                                                                             </div>
                                                                         </div>
                                                                     </div>
                                                                 ) : (
                                                                     <div className="py-6 text-center text-xs text-muted-foreground">{t('暂无符合条件的素材', 'No assets matched')}</div>
                                                                 )}
                                                             </div>
                                                         </div>
                                                     )}
                                            </div>

                                            <div className="rounded-lg border border-white/10 bg-black/20 p-3 space-y-3">
                                                <div className="flex items-center justify-between gap-2">
                                                    <div>
                                                        <div className="text-[11px] font-bold uppercase tracking-[0.14em] text-white/70">{t('生成历史', 'Generation History')}</div>
                                                    </div>
                                                    <button
                                                        type="button"
                                                        onClick={() => fetchSubjectGenerationHistory(viewingEntity)}
                                                        disabled={subjectGenerationHistoryLoading}
                                                        className="inline-flex items-center gap-1 rounded border border-white/10 bg-white/5 px-2 py-1 text-[11px] text-white/80 hover:bg-white/10 disabled:opacity-50"
                                                    >
                                                        <RefreshCw className={subjectGenerationHistoryLoading ? 'animate-spin' : ''} size={12} />
                                                        {t('刷新', 'Refresh')}
                                                    </button>
                                                </div>
                                                {subjectGenerationHistoryLoading ? (
                                                    <div className="flex items-center justify-center gap-2 rounded border border-dashed border-white/10 px-3 py-4 text-xs text-muted-foreground">
                                                        <Loader2 className="h-4 w-4 animate-spin" />
                                                    </div>
                                                ) : subjectGenerationHistory.length === 0 ? (
                                                    <div className="rounded border border-dashed border-white/10 px-3 py-4 text-center text-xs text-muted-foreground">
                                                        {t('无历史。', 'No history yet.')}
                                                    </div>
                                                ) : (
                                                    <div className="space-y-2 max-h-48 overflow-y-auto pr-1 custom-scrollbar">
                                                        {subjectGenerationHistory.map((item) => {
                                                            const itemId = String(item?.job_id || item?.id || Math.random()).trim();
                                                            const status = String(item?.status || '').trim().toLowerCase();
                                                            const canPreview = Boolean(item?.resultUrl);
                                                            const isDeleting = subjectGenerationHistoryDeletingId === itemId;
                                                            return (
                                                                <div key={itemId} className="rounded-lg border border-white/10 bg-black/30 p-2.5 flex gap-3">
                                                                    <div className="h-12 w-12 shrink-0 overflow-hidden rounded-md border border-white/10 bg-black/40 flex items-center justify-center">
                                                                        {canPreview ? (
                                                                            <SafeImage src={item.resultUrl} className="h-full w-full object-cover" fallback={<ImageIcon className="h-4 w-4 opacity-40" />} />
                                                                        ) : <ImageIcon className="h-4 w-4 opacity-40" />}
                                                                    </div>
                                                                    <div className="min-w-0 flex-1 space-y-1">
                                                                        <div className="flex items-start justify-between gap-2">
                                                                            <div className="truncate text-xs font-semibold text-white">{item.displayLabel}</div>
                                                                            <span className={`shrink-0 rounded-full px-1.5 py-0.5 text-[9px] font-bold uppercase ${status === 'completed' ? 'bg-emerald-500/15 text-emerald-200' : 'bg-amber-500/15 text-amber-100'}`}>{status}</span>
                                                                        </div>
                                                                        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                                                                            <button onClick={() => canPreview && updateEntityImage(item.resultUrl, false, viewingEntity, { skipAnalyze: true })} disabled={!canPreview} className="inline-flex items-center gap-1 rounded bg-white/5 px-1.5 py-0.5 text-[10px] text-white/80 hover:bg-white/10">
                                                                                <ImageIcon size={10} /> {t('设为当前', 'Use Result')}
                                                                            </button>
                                                                            <button onClick={() => handleDeleteSubjectGenerationHistoryItem(item)} disabled={isDeleting} className="inline-flex items-center gap-1 rounded bg-red-500/10 px-1.5 py-0.5 text-[10px] text-red-300 hover:bg-red-500/20">
                                                                                <Trash2 size={10} /> {t('删除', 'Delete')}
                                                                            </button>
                                                                        </div>
                                                                    </div>
                                                                </div>
                                                            );
                                                        })}
                                                    </div>
                                                )}
                                            </div>
                                        </div>
                                    )}

                                    </div>
                                    )}

                                    {viewingEntityTab === 'advanced' && (
                                        <div className="flex flex-col h-full space-y-4">
                                            <div className="mb-4">
                                                <h4 className="text-xs font-bold uppercase text-muted-foreground mb-2">{t('修改资产', 'Modify Asset')}</h4>

                                                {viewingEntity?.subject_type === 'environment' && (
                                                    <div className="mb-4 space-y-2 border border-white/10 rounded-md p-3 bg-white/5">
                                                        <div className="text-xs font-medium text-white/80">{t('旋转环境基准图', 'Rotate Environment')}</div>
                                                        <div className="text-[10px] text-white/50 mb-2">
                                                            {t('选择需要旋转到视野正前方的角度，生成时会自动对四向拼图进行循环移位重排。', 'Select the angle to rotate to the front (0 degree position). The four-direction grid will be shifted accordingly.')}
                                                        </div>
                                                        <div className="flex gap-2">
                                                            {[90, 180, 270].map(angle => (
                                                                <button
                                                                    key={angle}
                                                                    className="flex-1 py-1.5 px-3 bg-white/10 hover:bg-white/20 text-white rounded text-xs transition-colors disabled:opacity-50"
                                                                    disabled={generating || isAdvancedLocalModifying}
                                                                    onClick={async () => {
                                                                        const base = viewingEntity?.generation_prompt_cn || '';
                                                                        const appendInstruction = `请将当前的四向拼图中的${angle}度视野旋转到最前方的0度格（原左上宫格位置），然后其余角度（${(angle + 90) % 360}度，${(angle + 180) % 360}度，${(angle + 270) % 360}度）依顺时针的相对顺序自然对应到接下来的几个格子（90度格，180度格，270度格），保持各宫格排布的相对顺序不乱。`;
                                                                        const finalPrompt = base ? `${base}\n\n【旋转指令】：${appendInstruction}` : appendInstruction;

                                                                        const autoRefs = [];
                                                                        if (viewingEntity?.image_url) {
                                                                            autoRefs.push({
                                                                                url: viewingEntity.image_url,
                                                                                type: 'image',
                                                                                weight: 0.8
                                                                            });
                                                                        }
                                                                        
                                                                        if (onLog) onLog(t('正在旋转生成新图片...', 'Rotating and generating new image...'), 'info');
                                                                        try {
                                                                            await handleGenerate(viewingEntity, autoRefs, finalPrompt, null, { preserveStoredPrompt: true });
                                                                            if (onLog) onLog(t('旋转指令提交成功', 'Rotation submitted successfully'), 'success');
                                                                        } catch (err) {
                                                                            console.error(err);
                                                                            if (onLog) onLog(t('生成失败', 'Generation failed'), 'error');
                                                                        }
                                                                    }}
                                                                >
                                                                    {t('旋转 ', 'Rotate ')} {angle}°
                                                                </button>
                                                            ))}
                                                        </div>
                                                    </div>
                                                )}
                                                <p className="text-[10px] text-white/50 mb-4">
                                                    {t('局部修改会按指令改这张图。提质重生只提高分辨率，以当前原图为参考，不改变画面内容。环境和衍生环境都可以按布局板调整相机：模型写脚本，Blender 渲调整白模。主环境用已有净板约束风格，衍生环境用这一张衍生环境图约束风格，再重新生图。', 'Local Modify follows the instruction. Enhance regenerates the current image at a higher resolution and keeps the picture unchanged. An environment or a derived environment can move the camera from the layout plate: a model writes the script and Blender renders an adjusted white model. A main environment keeps style from its clean plate. A derived environment keeps style from its own picture, then the image is generated again.')}
                                                </p>
                                                {renderEnvironmentConsistencyControls(viewingEntity)}
                                            </div>
                                            <div className="flex-1 min-h-[250px]">
                                                <textarea
                                                    className="w-full h-full text-sm bg-white/5 border border-white/10 rounded-md p-4 text-white placeholder-white/30 resize-y outline-none focus:border-primary/50"
                                                    placeholder={t("输入局部修改指令（例如：把狗的颜色换成黑色）...", "Enter local modification instructions (e.g., change the dog's color to black)...")}
                                                    value={advancedInstruction}
                                                    onChange={e => setAdvancedInstruction(e.target.value)}
                                                />
                                            </div>
                                            {isEnvironmentEntity(viewingEntity) && (
                                                <div className="rounded-md border border-white/10 bg-white/5 p-3 space-y-2">
                                                    <div className="text-xs font-medium text-white/80">{t('调整相机', 'Adjust camera')}</div>
                                                    <div className="text-[10px] text-white/50 leading-relaxed">
                                                        {owningLayoutEntity(viewingEntity, allEntities)
                                                            ? (isMainEnvironmentEntity(viewingEntity)
                                                                ? t('用上面的修改要求移动相机。布局板定这一间，已有净板只约束材质和笔触。', 'The instruction above moves the camera. The layout plate holds the room. The existing clean plate only constrains material and brushwork.')
                                                                : t('用上面的修改要求移动相机。布局板来自所属主环境。这一张衍生环境图只约束风格，白模定墙、门和取景。', 'The instruction above moves the camera. The layout plate comes from the owning main environment. This derived picture only constrains style. The white model sets the walls, doors, and framing.'))
                                                            : (isMainEnvironmentEntity(viewingEntity)
                                                                ? t('还没有布局板。先到设计资产生成白模。', 'There is no layout plate yet. Generate the white model from Design Asset first.')
                                                                : t('所属主环境还没有布局板。先到主环境生成白模。', 'The owning main environment has no layout plate yet. Generate its white model first.'))}
                                                    </div>
                                                    <button
                                                        type="button"
                                                        className="w-full bg-white/10 hover:bg-white/20 text-white border-none py-3 flex items-center justify-center gap-2 rounded-md disabled:opacity-50 disabled:cursor-not-allowed"
                                                        disabled={!advancedInstruction.trim() || !owningLayoutEntity(viewingEntity, allEntities) || !String(viewingEntity?.image_url || '').trim() || cameraAdjustBusy || isAdvancedLocalModifying || generating || viewingEntityImageLocked}
                                                        onClick={() => { void handleAdjustEnvironmentCamera(viewingEntity, advancedInstruction); }}
                                                    >
                                                        {cameraAdjustBusy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Box className="w-4 h-4" />}
                                                        <span className="font-semibold text-sm">
                                                            {cameraAdjustBusy ? t('调整相机中...', 'Adjusting camera...') : t('调整相机并重生', 'Adjust camera and repaint')}
                                                        </span>
                                                    </button>
                                                </div>
                                            )}
                                            <div className="flex items-center gap-2 mt-4 pb-4">
                                                <button
                                                    type="button"
                                                    className="flex-1 bg-white/10 hover:bg-white/20 text-white border-none py-6 flex items-center justify-center gap-2 rounded-md"
                                                    disabled={!advancedInstruction.trim() || !String(viewingEntity?.image_url || '').trim() || isAdvancedLocalModifying || generating || cameraAdjustBusy}
                                                    onClick={() => { void submitAdvancedLocalModify(viewingEntity, advancedInstruction); }}
                                                >
                                                    {isAdvancedLocalModifying ? <Loader2 className="w-4 h-4 animate-spin" /> : <Paintbrush className="w-4 h-4" />}
                                                    <span className="font-semibold text-sm">{t('局部修改', 'Local Modify')}</span>
                                                </button>

                                                <button
                                                    type="button"
                                                    className="flex-1 bg-primary/20 hover:bg-primary/30 text-primary border-none py-6 flex flex-col items-center justify-center py-2 h-auto min-h-12 rounded-md"
                                                    disabled={!String(viewingEntity?.image_url || '').trim() || isAdvancedLocalModifying || generating || cameraAdjustBusy}
                                                    onClick={() => { void submitAssetQualityRegen(viewingEntity); }}
                                                >
                                                    <div className="flex items-center gap-2">
                                                        {generating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                                                        <span className="font-semibold text-sm">{t('提质重生', 'Enhance')}</span>
                                                    </div>
                                                </button>
                                            </div>
                                        </div>
                                    )}

                                </div>
                                
                                <div className="p-4 border-t border-white/10 bg-black/20 flex flex-col gap-2">
                                    <div className="flex justify-end gap-3">
                                    <button 
                                        onClick={(e) => handleDeleteEntity(e, viewingEntity)}
                                        className="px-4 py-2 bg-red-500/10 hover:bg-red-500/20 text-red-500 rounded-md text-sm font-bold transition-colors flex items-center gap-2"
                                    >
                                        <Trash2 size={16} /> Delete
                                    </button>
                                    {viewingEntityTab === 'generate' && isMainEnvironmentEntity(viewingEntity) && (
                                        <>
                                        <button
                                            onClick={() => { handleGenerateLayout(viewingEntity); }}
                                            disabled={viewingEntityImageLocked || layoutBusyId === String(viewingEntity?.id || '')}
                                            className="px-4 py-2 bg-white/10 hover:bg-white/15 text-white rounded-md text-sm font-bold transition-colors flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                                        >
                                            {layoutBusyId === String(viewingEntity?.id || '') ? (
                                                <RefreshCw className="animate-spin" size={16} />
                                            ) : (
                                                <Box size={16} />
                                            )}
                                            {layoutBusyId === String(viewingEntity?.id || '')
                                                ? t('白模中...', 'Modeling...')
                                                : t('生成白模', 'Generate white model')}
                                        </button>
                                        <button
                                            onClick={() => { openWhiteModelPreview(viewingEntity); }}
                                            disabled={!whiteModelPaintUrl(viewingEntity)}
                                            className="px-4 py-2 bg-white/10 hover:bg-white/15 text-white rounded-md text-sm font-bold transition-colors flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                                            title={whiteModelPaintUrl(viewingEntity)
                                                ? t('查看白模', 'View white model')
                                                : t('还没有白模', 'No white model yet')}
                                        >
                                            <Eye size={16} />
                                            {t('查看白模', 'View white model')}
                                        </button>
                                        <button
                                            onClick={() => { openLayoutPlatePreview(viewingEntity); }}
                                            disabled={!layoutPlateUrl(viewingEntity)}
                                            className="px-4 py-2 bg-white/10 hover:bg-white/15 text-white rounded-md text-sm font-bold transition-colors flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                                            title={layoutPlateUrl(viewingEntity)
                                                ? t('查看布局', 'View layout plate')
                                                : t('还没有布局板', 'No layout plate yet')}
                                        >
                                            <PanelsTopLeft size={16} />
                                            {t('查看布局', 'View layout')}
                                        </button>
                                        <label className="flex items-center gap-2 px-2 text-sm text-white cursor-pointer">
                                            <input
                                                type="checkbox"
                                                checked={whiteModelAsReference}
                                                onChange={(e) => setWhiteModelAsReference(e.target.checked)}
                                                className="rounded bg-black/40 border-white/10"
                                            />
                                            {t('以白模为参考图', 'Use white model as reference')}
                                        </label>
                                        </>
                                    )}
                                    {viewingEntityTab === 'generate' && (
                                        <button 
                                            onClick={() => {
                                                handleGenerateFromPage(viewingEntity, viewingGridRegenPlan);
                                            }}
                                            disabled={
                                                viewingEntityImageLocked
                                                || generating
                                                || gridRegenPreparing
                                                || (
                                                    derivedImageGenMode === 'regen' && isGridCropDerivedEntity(viewingEntity)
                                                        ? (!viewingGridRegenPlan?.ok || !gridRegenPromptFor(viewingEntity, viewingGridRegenPlan))
                                                        : !String(getEntityPromptByLang(viewingEntity, effectivePromptSubmitLang) || '').trim()
                                                )
                                            }
                                            className="px-4 py-2 bg-primary hover:bg-primary/90 text-black rounded-md text-sm font-bold transition-colors flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed"
                                        >
                                            {(generating || gridRegenPreparing || viewingEntityImageLocked) ? (
                                                <RefreshCw className="animate-spin" size={16} />
                                            ) : (
                                                <Wand2 size={16} />
                                            )}
                                            {(generating || gridRegenPreparing || viewingEntityImageLocked)
                                                ? t('生成中...', 'Generating...')
                                                : (derivedImageGenMode === 'regen' && isGridCropDerivedEntity(viewingEntity)
                                                    ? t('重生修正', 'Regen from cell')
                                                    : t('生成图片', 'Generate Image'))}
                                        </button>
                                    )}
                                    </div>
                                </div>
                            </div>
                        </motion.div>
                    </div>
                        );
                    })()
                )}
            </AnimatePresence>

            {/* Image Selection Modal */}
            <AnimatePresence>
                {showImageModal && (
                    (() => {
                        const selectedEntityImageLocked = isSubjectImageActionLocked(selectedEntity) || (isBatchGeneratingEntities && !selectedEntity?.image_url && !getSubjectImageJobEntry(selectedEntity));
                        const selectedEntityHasRunningImageJob = Boolean(selectedEntity?.id && getSubjectImageJobEntry(selectedEntity)) || (isBatchGeneratingEntities && !selectedEntity?.image_url && !getSubjectImageJobEntry(selectedEntity));
                        return (
                    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
                        <motion.div 
                            initial={{ opacity: 0, scale: 0.95 }}
                            animate={{ opacity: 1, scale: 1 }}
                            exit={{ opacity: 0, scale: 0.95 }}
                            className="bg-[#1e1e1e] border border-white/10 rounded-xl w-full max-w-2xl h-[650px] flex flex-col shadow-2xl overflow-hidden"
                        >
                            <div className="flex justify-between items-center p-4 border-b border-white/10 bg-black/20">
                                <h3 className="font-bold text-lg">{t('为主体选择图片', 'Select Image for')} {selectedEntity?.name}</h3>
                                <div className="flex items-center gap-2">
                                    <button
                                        type="button"
                                        onClick={() => void handleRemoveEntityImage(selectedEntity)}
                                        disabled={selectedEntityImageLocked || !selectedEntity?.image_url}
                                        className="inline-flex items-center gap-1 rounded border border-amber-400/25 bg-amber-500/10 px-2.5 py-1.5 text-xs font-bold text-amber-100 hover:bg-amber-500/20 disabled:opacity-50 disabled:cursor-not-allowed"
                                        title={selectedEntityImageLocked ? t('图片任务运行中，不能移除图片', 'Image job is running; image removal is disabled') : t('移除图片关联', 'Remove image association')}
                                    >
                                        <Unlink size={14} />
                                        {t('移除图片', 'Remove Image')}
                                    </button>
                                    <button onClick={() => setShowImageModal(false)} className="text-white/50 hover:text-white">
                                        <X size={20} />
                                    </button>
                                </div>
                            </div>

                            {selectedEntityImageLocked && (
                                <div className="px-4 py-2 border-b border-amber-400/20 bg-amber-500/10 text-xs text-amber-100">
                                    {t('当前主体图片任务运行中。更换、上传、移除和高级改图操作已暂时锁定；如需处理，请先停止任务。', 'A subject image job is currently running. Replace, upload, remove, and advanced image editing actions are temporarily locked; stop the job first if you need to modify the image.')}
                                </div>
                            )}

                            <div className="flex border-b border-white/10">
                                {['library', 'upload', 'generate', 'advanced'].map(tab => (
                                    <button
                                        key={tab}
                                        onClick={() => setImageModalTab(tab)}
                                        disabled={selectedEntityImageLocked && tab !== 'generate'}
                                        className={`flex-1 py-3 text-sm font-medium border-b-2 transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${imageModalTab === tab ? 'border-primary text-primary bg-primary/5' : 'border-transparent text-muted-foreground hover:text-white hover:bg-white/5'}`}
                                    >
                                        {tab === 'library'
                                            ? t('素材库', 'Library')
                                            : tab === 'upload'
                                                ? t('上传', 'Upload')
                                                : tab === 'generate'
                                                    ? t('生成', 'Generate')
                                                    : t('高级', 'Advanced')}
                                    </button>
                                ))}
                            </div>

                            <div
                                ref={imageLibraryViewportRef}
                                onScroll={(e) => setImageLibraryScrollTop(e.currentTarget.scrollTop || 0)}
                                className="flex-1 overflow-y-auto p-4 custom-scrollbar"
                            >
                                {imageModalTab === 'library' && (
                                    <div className="space-y-4">
                                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                                            <select
                                                value={assetEpisodeFilter}
                                                onChange={(e) => setAssetEpisodeFilter(e.target.value)}
                                                className="bg-black/40 border border-white/10 rounded-md px-2 py-2 text-xs text-white focus:border-primary/50 outline-none"
                                            >
                                                <option value="all">{t('全部分集', 'All Episodes')}</option>
                                                {assetEpisodeOptions.map((item) => (
                                                    <option key={item.value} value={item.value}>{item.label}</option>
                                                ))}
                                            </select>
                                            <select
                                                value={assetImageTypeFilter}
                                                onChange={(e) => setAssetImageTypeFilter(e.target.value)}
                                                className="bg-black/40 border border-white/10 rounded-md px-2 py-2 text-xs text-white focus:border-primary/50 outline-none"
                                            >
                                                {assetScopedImageTypeOptions.map((item) => (
                                                    <option key={item.value} value={item.value}>{item.label}</option>
                                                ))}
                                            </select>
                                            <select
                                                value={assetNameFilter}
                                                onChange={(e) => setAssetNameFilter(e.target.value)}
                                                disabled={assetNameOptions.length === 0}
                                                className="bg-black/40 border border-white/10 rounded-md px-2 py-2 text-xs text-white focus:border-primary/50 outline-none disabled:opacity-50"
                                            >
                                                {assetNameOptions.length === 0 ? (
                                                    <option value="">{t('暂无可选素材', 'No matching assets')}</option>
                                                ) : (
                                                    assetNameOptions.map((item) => (
                                                        <option key={item.value} value={item.value}>{item.label}</option>
                                                    ))
                                                )}
                                            </select>
                                        </div>

                                        <div className="text-[11px] text-muted-foreground">
                                            {t('当前筛选命中素材：', 'Matched assets: ')}{libraryFilteredAssets.length}
                                        </div>

                                        {assetsLoading ? (
                                            <div className="text-center py-16 text-muted-foreground text-sm flex items-center justify-center gap-2">
                                                <Loader2 className="w-4 h-4 animate-spin" />
                                                {t('加载素材中...', 'Loading assets...')}
                                            </div>
                                        ) : selectedLibraryAsset ? (
                                            <div className="rounded-xl border border-white/10 bg-black/30 p-3 space-y-3">
                                                <div className="aspect-video sm:aspect-[16/9] bg-black/40 rounded-lg overflow-hidden border border-white/10">
                                                    <SafeImage
                                                        src={selectedLibraryAsset.url}
                                                        alt={getAssetDisplayName(selectedLibraryAsset)}
                                                        className="w-full h-full object-contain"
                                                    />
                                                </div>
                                                <div className="space-y-1.5">
                                                    <div className="text-sm font-semibold text-white break-words leading-snug" title={getAssetDisplayName(selectedLibraryAsset)}>{getAssetDisplayName(selectedLibraryAsset)}</div>
                                                    <div className="text-[11px] text-muted-foreground truncate">
                                                        {t('分集：', 'Episode: ')}{getAssetEpisodeLabel(selectedLibraryAsset)}
                                                    </div>
                                                    <div className="text-[11px] text-muted-foreground truncate">
                                                        {t('类型：', 'Type: ')}{getAssetImageTypeLabel(getAssetImageType(selectedLibraryAsset) || t('未标注', 'Unknown'))}
                                                    </div>
                                                    <div className="text-[11px] text-muted-foreground truncate">
                                                        {t('项目：', 'Project: ')}{getAssetProjectLabel(selectedLibraryAsset)}
                                                    </div>
                                                </div>
                                                <div className="flex gap-2 w-full">
                                                    <button
                                                        type="button"
                                                        onClick={async () => {
                                                            if (selectedEntityImageLocked) {
                                                                notifySubjectImageActionLocked(selectedEntity);
                                                                return;
                                                            }
                                                            await handleSelectAsset(selectedLibraryAsset, true);
                                                        }}
                                                        disabled={selectedEntityImageLocked || assetReuseBusy}
                                                        title={t('同时使用该素材的图片与其绑定的锚点来替换当前实体', 'Replace image and its associated anchor.')}
                                                        className="flex-1 rounded-md px-3 py-2 text-xs font-bold bg-primary/80 hover:bg-primary text-black disabled:opacity-50 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1.5"
                                                    >
                                                        {assetReuseBusy ? <Loader2 className="animate-spin" size={14} /> : null}
                                                        {assetReuseBusy ? t('复用中...', 'Reusing...') : t('复用资产', 'Reuse Asset')}
                                                    </button>
                                                    <button
                                                        type="button"
                                                        onClick={() => {
                                                            setRefImage(buildRefImageFromLibraryAsset(selectedLibraryAsset));
                                                            setRefSelectionMode(null);
                                                            setImageModalTab('generate');
                                                        }}
                                                        disabled={assetReuseBusy}
                                                        title={t('仅作为生图参考图提交，不覆盖当前实体图片与锚点', 'Submit as generation reference only; do not overwrite entity image or anchor')}
                                                        className="flex-1 rounded-md px-3 py-2 text-xs font-bold bg-secondary hover:bg-secondary/80 text-secondary-foreground border border-border disabled:opacity-50"
                                                    >
                                                        {t('仅参考', 'Reference Only')}
                                                    </button>
                                                </div>
                                            </div>
                                        ) : (
                                            <div className="text-center py-16 text-muted-foreground text-sm">
                                                {t('暂无符合条件的图片素材', 'No image assets matched')}
                                            </div>
                                        )}
                                    </div>
                                )}

                                {imageModalTab === 'upload' && (
                                    <div className="flex flex-col items-center justify-center h-full space-y-4">
                                        <div className="p-8 border-2 border-dashed border-white/10 rounded-xl bg-black/20 hover:border-primary/50 hover:bg-primary/5 transition-all w-full max-w-sm flex flex-col items-center justify-center cursor-pointer relative">
                                            <input 
                                                type="file" 
                                                accept="image/*" 
                                                onChange={handleUpload}
                                                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
                                                disabled={uploadState !== 'idle' || selectedEntityImageLocked} 
                                            />
                                            {uploadState !== 'idle' ? (
                                                uploadState === 'completed' ? (
                                                    <CheckCircle className="text-green-500 mb-2" size={32} />
                                                ) : uploadState === 'analyzing' ? (
                                                    <RefreshCw className="animate-spin text-purple-400 mb-2" size={32} />
                                                ) : (
                                                    <RefreshCw className="animate-spin text-blue-400 mb-2" size={32} />
                                                )
                                            ) : (
                                                <Upload className="text-muted-foreground mb-2" size={32} />
                                            )}
                                            <span className={`text-sm font-medium ${
                                                uploadState === 'uploading' ? 'text-blue-400' :
                                                uploadState === 'analyzing' ? 'text-purple-400' :
                                                uploadState === 'completed' ? 'text-green-500' :
                                                'text-muted-foreground'
                                            }`}>
                                                {uploadState === 'uploading' && t('正在上传...', 'Uploading...')}
                                                {uploadState === 'analyzing' && t('正在分析...', 'Analyzing...')}
                                                {uploadState === 'completed' && t('已提交后台分析', 'Submitted to background analysis')}
                                                {uploadState === 'idle' && t('点击或拖拽图片到此处', 'Click or drop image here')}
                                            </span>
                                        </div>
                                        
                                        <div className="w-full max-w-sm mt-8">
                                             <div className="text-xs text-muted-foreground mb-2 uppercase font-bold tracking-wider">{t('或通过 URL 导入', 'Or import from URL')}</div>
                                             <div className="flex gap-2">
                                                <input 
                                                    id="url-import-input"
                                                    type="text" 
                                                    placeholder={t('请输入图片链接（https://...）', 'Enter image URL (https://...)')} 
                                                    className="flex-1 bg-black/40 border border-white/10 rounded-md px-3 py-2 text-sm focus:border-primary/50 outline-none"
                                                    disabled={selectedEntityImageLocked || uploadState !== 'idle'}
                                                    onKeyDown={async (e) => {
                                                        if (e.key === 'Enter') {
                                                            const url = e.target.value;
                                                            if (!url) return;
                                                            setUploadState('analyzing');
                                                            const updatedEntity = await updateEntityImage(url, false, null, { skipAnalyze: true });
                                                            if (updatedEntity) {
                                                                const analyzed = await handleAnalyzeEntity(updatedEntity);
                                                                if (!analyzed) {
                                                                    setUploadState('idle');
                                                                    return;
                                                                }
                                                                setUploadState('completed');
                                                                setTimeout(() => {
                                                                    setShowImageModal(false);
                                                                    setUploadState('idle');
                                                                }, 1500);
                                                            } else {
                                                                setUploadState('idle');
                                                            }
                                                        }
                                                    }}
                                                />
                                                <button 
                                                    disabled={selectedEntityImageLocked || uploadState !== 'idle'} 
                                                    className="p-2 bg-white/10 hover:bg-white/20 rounded-md disabled:opacity-50 disabled:cursor-not-allowed"
                                                    onClick={async () => {
                                                        const el = document.getElementById('url-import-input');
                                                        const url = el?.value;
                                                        if (!url) return;
                                                        setUploadState('analyzing');
                                                        const updatedEntity = await updateEntityImage(url, false, null, { skipAnalyze: true });
                                                        if (updatedEntity) {
                                                            const analyzed = await handleAnalyzeEntity(updatedEntity);
                                                            if (!analyzed) {
                                                                setUploadState('idle');
                                                                return;
                                                            }
                                                            setUploadState('completed');
                                                            setTimeout(() => {
                                                                setShowImageModal(false);
                                                                setUploadState('idle');
                                                            }, 1500);
                                                        } else {
                                                            setUploadState('idle');
                                                        }
                                                    }}
                                                >
                                                    <LinkIcon size={18} />
                                                </button>
                                             </div>
                                        </div>
                                    </div>
                                )}

                                {imageModalTab === 'advanced' && (
                                    <div className="flex flex-col h-full">
                                        <div className="mb-4">
                                            <h4 className="text-xs font-bold uppercase text-muted-foreground mb-2">{t('高级优化', 'Advanced Refinement')}</h4>
                                            <p className="text-[10px] text-white/50 mb-4">
                                                Use AI to refine or modify the image with step-by-step instructions.
                                            </p>
                                        </div>
                                        <div className="flex-1">
                                            <RefineControl 
                                                originalText={selectedEntity?.generation_prompt_cn || ""}
                                                onUpdate={(txt) => {
                                                    setPrompt(txt);
                                                    setPromptDrafts(prev => ({ ...prev, cn: txt }));
                                                }}
                                                currentImage={selectedEntity?.image_url}
                                                onImageUpdate={updateEntityImage}
                                                projectId={projectId}
                                                featureInjector={(text) => {
                                                    const epInfo = currentEpisode?.episode_info || {};
                                                    const processed = processPrompt(text, epInfo, allEntities);
                                                    return { text: processed, modified: processed !== text };
                                                }}
                                                onPickMedia={(cb) => openMediaPicker(cb, {
                                                    entityId: selectedEntity?.id,
                                                    disableShotFilter: true,
                                                    defaultSecondaryKind: 'entity',
                                                    defaultSubCategory: 'character',
                                                })}
                                                type="image"
                                            />
                                        </div>
                                    </div>
                                )}

                                {imageModalTab === 'generate' && (
                                    <div className="flex flex-col h-full">
                                        {selectedEntityHasRunningImageJob && (
                                            <div className="mb-3 rounded border border-amber-400/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-100 flex items-center justify-between gap-3">
                                                <div className="flex items-center gap-2">
                                                    {stoppingSubjectImageJobs[String(selectedEntity.id)] ? <Loader2 className="animate-spin" size={12} /> : <RefreshCw className="animate-spin" size={12} />}
                                                    {stoppingSubjectImageJobs[String(selectedEntity.id)]
                                                        ? t('该主体停止请求发送中，请稍候。', 'Stop request is being sent for this subject. Please wait.')
                                                        : String(subjectImageJobs[String(selectedEntity.id)]?.status || '').toLowerCase() === 'persisting'
                                                            ? t('该主体已完成生成，待文件落库后会自动加载稳定图片地址。', 'This subject finished generation and is waiting for file persistence. The stable image URL will load automatically once ready.')
                                                        : String(subjectImageJobs[String(selectedEntity.id)]?.status || '').toLowerCase() === 'running'
                                                            ? t('该主体正在运行中，即使关闭窗口也会继续。', 'This subject is running in background and will continue even if you close this window.')
                                                            : String(subjectImageJobs[String(selectedEntity.id)]?.status || '').toLowerCase() === 'queued'
                                                                ? t('该主体正在排队中，开始后将自动运行。', 'This subject is queued and will run automatically once started.')
                                                                : t('该主体正在生成中，即使关闭窗口也会继续。', 'This subject is generating in background and will continue even if you close this window.')}
                                                </div>
                                                <button
                                                    type="button"
                                                    onClick={handleForceStopSubjectImage}
                                                    disabled={Boolean(stoppingSubjectImageJobs[String(selectedEntity.id)])}
                                                    className="shrink-0 inline-flex items-center gap-1 rounded border border-red-400/30 bg-red-500/15 px-2 py-1 text-[11px] font-bold text-red-100 hover:bg-red-500/25 transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
                                                    title={t('强制停止该主体的后台图片任务，并解除当前运行状态', 'Force-stop this subject background image task and clear the current running state')}
                                                >
                                                    {stoppingSubjectImageJobs[String(selectedEntity.id)] ? <Loader2 className="animate-spin" size={12} /> : <X size={12} />}
                                                    {stoppingSubjectImageJobs[String(selectedEntity.id)] ? t('停止中', 'Stopping') : t('停止', 'Stop')}
                                                </button>
                                            </div>
                                        )}
                                        {isGridCropDerivedEntity(selectedEntity) && (
                                            <div className="mb-4 rounded-lg border border-white/10 bg-black/20 p-3 space-y-2">
                                                <div className="text-[10px] uppercase font-bold tracking-wider text-muted-foreground">{t('宫格生图方式', 'Grid image mode')}</div>
                                                <div className="flex gap-2">
                                                    <button
                                                        type="button"
                                                        onClick={() => setDerivedImageGenMode('crop')}
                                                        className={`flex-1 rounded-md px-3 py-2 text-xs font-bold border ${derivedImageGenMode === 'crop' ? 'bg-primary/20 text-primary border-primary/50' : 'bg-black/40 text-white/70 border-white/10 hover:bg-white/10'}`}
                                                    >
                                                        {t('裁剪宫格', 'Crop cell')}
                                                    </button>
                                                    <button
                                                        type="button"
                                                        onClick={() => setDerivedImageGenMode('regen')}
                                                        className={`flex-1 rounded-md px-3 py-2 text-xs font-bold border ${derivedImageGenMode === 'regen' ? 'bg-primary/20 text-primary border-primary/50' : 'bg-black/40 text-white/70 border-white/10 hover:bg-white/10'}`}
                                                    >
                                                        {t('重生修正', 'Regen from cell')}
                                                    </button>
                                                </div>
                                                <p className="text-[11px] leading-relaxed text-white/60">
                                                    {derivedImageGenMode === 'regen'
                                                        ? t('下面是提交给生图模型的重生修正提示词，可直接修改。离开输入框或点保存后写入该衍生环境，裁剪宫格仍用原来的资产提示词。', 'The text below is the regen prompt sent to the image model. Edit it, then leave the field or click Save. Crop mode still uses the original asset prompt.')
                                                        : t('用已保存的对应宫格做一致性检查。没有这张图就重新裁剪并保存。要改的做局部修改，不用改的直接提质重生。', 'Check the saved matching cell. If that file is missing, crop and save it again. Edit locally when a change is required; otherwise enhance the cell.')}
                                                </p>
                                                {renderDerivedGridRegenEditor(selectedEntity, derivedGridRegenPlan)}
                                            </div>
                                        )}
                                        <textarea
                                            value={prompt}
                                            onChange={(e) => {
                                                const nextText = e.target.value;
                                                setPrompt(nextText);
                                                setPromptDrafts(prev => ({ ...prev, cn: nextText }));
                                            }}
                                            placeholder="Describe the image you want to generate. Use [Global Style] for episode style. Prefer CHAR:[@Name] (or [@Name]) to reference subjects."
                                            className="w-full h-32 bg-black/40 border border-white/10 rounded-lg p-4 text-sm focus:border-primary/50 outline-none resize-none mb-4"
                                        />
                                        
                                        {renderMaterialSourceImages(selectedEntity, 'mb-4')}
                                        {/* Auto-detected Visual Dependencies */}
                                        {parseVisualDependencies(selectedEntity?.visual_dependencies).length > 0 && (
                                            <div className="mb-4">
                                                <label className="text-[10px] uppercase font-bold text-muted-foreground mb-1 block">{t('资产参考', 'Asset References')}</label>
                                                <div className="flex gap-2 overflow-x-auto pb-2 custom-scrollbar">
                                                    {parseVisualDependencies(selectedEntity.visual_dependencies).map((dep, idx) => {
                                                        const depEntity = resolveDependencyEntity(dep, allEntities, selectedEntity?.episode_id, dependencyEpisodeNumberOf(episodes));
                                                        const depImageUrl = derivedDependencyImageUrl(selectedEntity, depEntity, allEntities);
                                                        const depExcluded = isVisualDepExcluded(dep);
                                                        const depSourceInfo = getDependencySourceInfo(depEntity, selectedEntity, dep);
                                                        
                                                        return (
                                                            <div
                                                                key={idx}
                                                                className={`flex-shrink-0 w-28 bg-black/40 border rounded-lg p-1.5 flex flex-col gap-0.5 relative group ${depExcluded ? 'border-white/5 opacity-55' : 'border-white/10'}`}
                                                                title={depExcluded
                                                                    ? t('已取消本次参考，点击右上角恢复', 'Cancelled for this generation; click corner to restore')
                                                                    : (depSourceInfo?.fullTitle || undefined)}
                                                            >
                                                                <button
                                                                    type="button"
                                                                    title={depExcluded ? t('恢复参考', 'Restore reference') : t('取消参考', 'Cancel reference')}
                                                                    onClick={(e) => {
                                                                        e.preventDefault();
                                                                        e.stopPropagation();
                                                                        toggleVisualDepExcluded(dep, depEntity);
                                                                    }}
                                                                    className={`absolute -top-1.5 -right-1.5 z-30 h-5 w-5 rounded-full border flex items-center justify-center shadow-sm ${depExcluded ? 'bg-emerald-500/90 border-emerald-300/40 text-black' : 'bg-black/80 border-white/20 text-white/80 hover:text-white hover:bg-red-500/80'}`}
                                                                >
                                                                    {depExcluded ? <RotateCcw size={10} /> : <X size={10} />}
                                                                </button>
                                                                <div className={`aspect-square bg-black rounded overflow-hidden relative ${depExcluded ? 'grayscale' : ''}`}>
                                                                     {depImageUrl ? (
                                                                         <button
                                                                             type="button"
                                                                             title={t('查看大图', 'View large image')}
                                                                             onClick={(e) => {
                                                                                 e.preventDefault();
                                                                                 e.stopPropagation();
                                                                                 openAssetRefPreview(depImageUrl, depEntity?.name || dep);
                                                                             }}
                                                                             className="absolute inset-0 cursor-zoom-in"
                                                                         >
                                                                             <SafeImage src={depImageUrl} alt={dep} className="w-full h-full object-cover" {...getSubjectImageRetryProps(depEntity.id, depImageUrl)} />
                                                                         </button>
                                                                     ) : (
                                                                         <div className="w-full h-full flex items-center justify-center bg-white/5">
                                                                             <Users size={16} className="text-white/20"/>
                                                                         </div>
                                                                     )}
                                                                     {depExcluded && (
                                                                         <div className="absolute inset-0 bg-black/70 flex items-center justify-center">
                                                                             <span className="text-[9px] font-bold text-white/80">{t('已取消', 'Cancelled')}</span>
                                                                         </div>
                                                                     )}
                                                                </div>
                                                                <div className={`text-[10px] truncate font-bold px-0.5 ${depExcluded ? 'text-white/40 line-through' : 'text-white'}`} title={depSourceInfo?.fullTitle || dep}>
                                                                    {depEntity ? depEntity.name : dep}
                                                                </div>
                                                                {(() => {
                                                                    const cell = derivedCellReference(selectedEntity, allEntities);
                                                                    if (!cell?.url || cell.url !== depImageUrl) return null;
                                                                    return (
                                                                        <div className="text-[8px] text-sky-200/80 px-0.5 truncate" title={cell.url}>
                                                                            {`${t('分图', 'Cell')} ${cell.position}${cell.degree != null ? `${cell.degree}°` : ''}`}
                                                                        </div>
                                                                    );
                                                                })()}
                                                                {renderDependencySourceCaption(depEntity, selectedEntity, dep, { excluded: depExcluded })}
                                                                {depExcluded ? (
                                                                    <div className="text-[8px] text-amber-300/80 px-0.5">{t('本次不引用', 'Skipped now')}</div>
                                                                ) : !depEntity ? (
                                                                    <div className="text-[8px] text-red-400 px-0.5">
                                                                        {entityListLoading ? t('加载中', 'Loading') : t('未找到', 'Not Found')}
                                                                    </div>
                                                                ) : null}
                                                            </div>
                                                        );
                                                    })}
                                                </div>
                                            </div>
                                        )}
                                        
                                        {/* Reference Image Select */}
                                        <div className="mb-4 relative">
                                                 <label className="text-[10px] uppercase font-bold text-muted-foreground mb-1 block">{t('参考图（可选）', 'Ref Image (Optional)')}</label>
                                                 
                                                 {!refImage ? (
                                                     <div className="flex gap-2 items-center">
                                                          <div className="flex-1 flex gap-2">
                                                              {/* Selection Buttons */}
                                                              <button 
                                                                onClick={() => setRefSelectionMode(refSelectionMode === 'assets' ? null : 'assets')}
                                                                className={`p-2 rounded border border-white/10 text-xs font-bold hover:bg-white/10 flex items-center gap-1 ${refSelectionMode === 'assets' ? 'bg-primary/20 text-primary border-primary/50' : 'bg-black/40 text-muted-foreground'}`}
                                                              >
                                                                  <FolderOpen size={14} /> Assets
                                                              </button>
                                                              <div className="relative overflow-hidden min-w-[6rem]">
                                                                  <button className="w-full p-2 bg-black/40 border border-white/10 rounded text-xs font-bold hover:bg-white/10 text-muted-foreground flex items-center gap-1 justify-center disabled:cursor-not-allowed" disabled={isUploadingRef}>
                                                                    {isUploadingRef ? <div className="w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin"></div> : <Upload size={14} />} {isUploadingRef ? t("上传中...", "Uploading...") : t("上传", "Upload")}
                                                                  </button>
                                                                  <input 
                                                                    type="file" 
                                                                    className="absolute inset-0 opacity-0 cursor-pointer disabled:cursor-not-allowed" disabled={isUploadingRef} 
                                                                    accept="image/*"
                                                                    onChange={handleRefUpload}
                                                                  />
                                                              </div>
                                                          </div>
                                                          
                                                          {/* URL Input (Fallback) */}
                                                          <div className="w-1/3 relative">
                                                              <input 
                                                                  type="text" 
                                                                  placeholder="URL..." 
                                                                  onBlur={(e) => {
                                                                      if (e.target.value) setRefImage({ url: e.target.value, name: 'External URL', type: 'image' });
                                                                  }}
                                                                  onKeyDown={(e) => {
                                                                        if (e.key === 'Enter' && e.target.value) setRefImage({ url: e.target.value, name: 'External URL', type: 'image' });
                                                                  }}
                                                                  className="w-full bg-black/40 border border-white/10 rounded px-2 py-2 text-xs text-white focus:border-primary/50 outline-none"
                                                              />
                                                          </div>
                                                     </div>
                                                 ) : (
                                                     // Selected Preview State
                                                     <div className="flex gap-3 bg-black/40 border border-white/10 rounded-lg p-2 items-center relative group">
                                                         <div className="w-10 h-10 bg-black rounded overflow-hidden flex-shrink-0 border border-white/5">
                                                             <SafeImage src={refImage.url} alt="ref" className="w-full h-full object-cover" />
                                                         </div>
                                                         <div className="flex-1 overflow-hidden">
                                                             <div className="text-xs font-bold text-white truncate">{refImage.name || 'Reference Image'}</div>
                                                             <div className="text-[10px] text-sky-200/90 truncate" title={[refImage.episode_label, refImage.type_label, refImage.name].filter(Boolean).join(' · ')}>
                                                                 {[
                                                                     refImage.episode_label || (refImage.episode_id ? getAssetEpisodeLabel(refImage) : ''),
                                                                     refImage.type_label || getEntityTypeShortLabel(refImage.entity_type || refImage.type),
                                                                 ].filter(Boolean).join(' · ') || t('已选参考图', 'Selected reference')}
                                                             </div>
                                                             <div className="text-[10px] text-muted-foreground flex gap-2 flex-wrap">
                                                                 {refImage.auto_matched || refImage.cross_episode ? (
                                                                     <span className="text-amber-300/85">
                                                                         {refImage.cross_episode
                                                                             ? t('跨集自动匹配', 'Auto · other ep')
                                                                             : t('自动匹配', 'Auto-matched')}
                                                                     </span>
                                                                 ) : null}
                                                                 <span>{refImage.dimensions || 'Unknown Size'}</span>
                                                                 {refImage.type && <span className="uppercase">{refImage.type}</span>}
                                                             </div>
                                                         </div>
                                                         <button 
                                                             onClick={() => setRefImage(null)}
                                                             className="p-1 hover:bg-white/10 rounded-md text-white/50 hover:text-white"
                                                         >
                                                             <X size={14} />
                                                         </button>
                                                     </div>
                                                 )}

                                                 <div className="mt-2 flex items-center gap-2">
                                                     <input 
                                                         type="checkbox" 
                                                         id="inheritAppearanceCheckbox"
                                                         checked={inheritAppearance}
                                                         onChange={(e) => setInheritAppearance(e.target.checked)}
                                                         className="rounded bg-black/40 border-white/10"
                                                     />
                                                     <label htmlFor="inheritAppearanceCheckbox" className="text-xs text-white/80 cursor-pointer">
                                                         {t('继承相貌（如果有参考图，将在提交前把相貌标签内容由参考图决定）', 'Inherit appearance from reference images')}
                                                     </label>
                                                 </div>

                                                 {/* Asset Picker Popover */}
                                                 {refSelectionMode === 'assets' && !refImage && (
                                                     <div className="absolute top-full left-0 right-0 mt-2 z-10 bg-[#09090b] border border-white/10 rounded-xl shadow-2xl overflow-hidden flex flex-col">
                                                         <div className="p-2 border-b border-white/10 flex justify-between items-center bg-black/20">
                                                             <span className="text-xs font-bold text-muted-foreground ml-2">{t('从素材中选择', 'Select from Assets')}</span>
                                                             <button onClick={() => setRefSelectionMode(null)}><X size={14} className="text-white/50 hover:text-white"/></button>
                                                         </div>
                                                         <div className="p-3 space-y-3">
                                                             <div className="grid grid-cols-3 gap-2">
                                                                 <select
                                                                     value={assetEpisodeFilter}
                                                                     onChange={(e) => setAssetEpisodeFilter(e.target.value)}
                                                                     className="bg-black/40 border border-white/10 rounded px-2 py-1.5 text-xs text-white focus:border-primary/50 outline-none"
                                                                 >
                                                                     <option value="all">{t('全部分集', 'All Episodes')}</option>
                                                                     {assetEpisodeOptions.map((item) => (
                                                                         <option key={item.value} value={item.value}>{item.label}</option>
                                                                     ))}
                                                                 </select>
                                                                 <select
                                                                     value={assetImageTypeFilter}
                                                                     onChange={(e) => setAssetImageTypeFilter(e.target.value)}
                                                                     className="bg-black/40 border border-white/10 rounded px-2 py-1.5 text-xs text-white focus:border-primary/50 outline-none"
                                                                 >
                                                                     {assetScopedImageTypeOptions.map((item) => (
                                                                         <option key={item.value} value={item.value}>{item.label}</option>
                                                                     ))}
                                                                 </select>
                                                                 <select
                                                                     value={assetNameFilter}
                                                                     onChange={(e) => setAssetNameFilter(e.target.value)}
                                                                     disabled={assetNameOptions.length === 0}
                                                                     className="bg-black/40 border border-white/10 rounded px-2 py-1.5 text-xs text-white focus:border-primary/50 outline-none disabled:opacity-50"
                                                                 >
                                                                     {assetNameOptions.length === 0 ? (
                                                                         <option value="">{t('暂无可选素材', 'No matching assets')}</option>
                                                                     ) : (
                                                                         assetNameOptions.map((item) => (
                                                                             <option key={item.value} value={item.value}>{item.label}</option>
                                                                         ))
                                                                     )}
                                                                 </select>
                                                             </div>
                                                             {assetsLoading ? (
                                                                 <div className="py-6 text-center text-xs text-muted-foreground flex items-center justify-center gap-2">
                                                                     <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                                                     {t('素材加载中...', 'Loading assets...')}
                                                                 </div>
                                                             ) : selectedLibraryAsset ? (
                                                                 <div className="flex gap-3 items-start">
                                                                     <div className="w-20 h-20 shrink-0 bg-black/40 rounded border border-white/10 overflow-hidden">
                                                                         <SafeImage src={selectedLibraryAsset.url} alt={getAssetDisplayName(selectedLibraryAsset)} className="w-full h-full object-cover" />
                                                                     </div>
                                                                     <div className="flex-1 min-w-0 space-y-1">
                                                                        <div className="text-xs font-semibold text-white break-words leading-snug" title={getAssetDisplayName(selectedLibraryAsset)}>{getAssetDisplayName(selectedLibraryAsset)}</div>
                                                                         <div className="text-[10px] text-muted-foreground">{t('分集：', 'Ep: ')}{getAssetEpisodeLabel(selectedLibraryAsset)}</div>
                                                                         <div className="text-[10px] text-muted-foreground">{t('类型：', 'Type: ')}{getAssetImageTypeLabel(getAssetImageType(selectedLibraryAsset) || '')}</div>
                                                                         <button
                                                                             onClick={() => {
                                                                                 setRefImage(buildRefImageFromLibraryAsset(selectedLibraryAsset));
                                                                                 setRefSelectionMode(null);
                                                                             }}
                                                                             className="mt-1 px-2.5 py-1 rounded text-xs font-bold bg-primary/80 hover:bg-primary text-white"
                                                                         >
                                                                             {t('选用', 'Use')}
                                                                         </button>
                                                                     </div>
                                                                 </div>
                                                             ) : (
                                                                 <div className="py-6 text-center text-xs text-muted-foreground">{t('暂无符合条件的素材', 'No assets matched')}</div>
                                                             )}
                                                         </div>
                                                     </div>
                                                 )}
                                        </div>

                                        <div className="flex justify-end items-center gap-2">
                                            {isMainEnvironmentEntity(selectedEntity) && (
                                                <>
                                                <button
                                                    onClick={() => { handleGenerateLayout(selectedEntity); }}
                                                    disabled={layoutBusyId === String(selectedEntity?.id || '') || selectedEntityHasRunningImageJob}
                                                    className="flex items-center space-x-2 bg-white/10 text-white px-4 py-2 rounded-lg font-bold hover:bg-white/15 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
                                                >
                                                    {layoutBusyId === String(selectedEntity?.id || '') ? (
                                                        <RefreshCw className="animate-spin" size={18} />
                                                    ) : (
                                                        <Box size={18} />
                                                    )}
                                                    <span>
                                                        {layoutBusyId === String(selectedEntity?.id || '')
                                                            ? t('白模中...', 'Modeling...')
                                                            : t('生成白模', 'Generate white model')}
                                                    </span>
                                                </button>
                                                <button
                                                    onClick={() => { openWhiteModelPreview(selectedEntity); }}
                                                    disabled={!whiteModelPaintUrl(selectedEntity)}
                                                    className="flex items-center space-x-2 bg-white/10 text-white px-4 py-2 rounded-lg font-bold hover:bg-white/15 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
                                                    title={whiteModelPaintUrl(selectedEntity)
                                                        ? t('查看白模', 'View white model')
                                                        : t('还没有白模', 'No white model yet')}
                                                >
                                                    <Eye size={18} />
                                                    <span>{t('查看白模', 'View white model')}</span>
                                                </button>
                                                <button
                                                    onClick={() => { openLayoutPlatePreview(selectedEntity); }}
                                                    disabled={!layoutPlateUrl(selectedEntity)}
                                                    className="flex items-center space-x-2 bg-white/10 text-white px-4 py-2 rounded-lg font-bold hover:bg-white/15 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
                                                    title={layoutPlateUrl(selectedEntity)
                                                        ? t('查看布局', 'View layout plate')
                                                        : t('还没有布局板', 'No layout plate yet')}
                                                >
                                                    <PanelsTopLeft size={18} />
                                                    <span>{t('查看布局', 'View layout')}</span>
                                                </button>
                                                <label className="flex items-center gap-2 px-2 text-sm text-white cursor-pointer">
                                                    <input
                                                        type="checkbox"
                                                        checked={whiteModelAsReference}
                                                        onChange={(e) => setWhiteModelAsReference(e.target.checked)}
                                                        className="rounded bg-black/40 border-white/10"
                                                    />
                                                    <span>{t('以白模为参考图', 'Use white model as reference')}</span>
                                                </label>
                                                </>
                                            )}
                                            <button
                                                onClick={handleGenerateFromPage}
                                                disabled={
                                                    generating
                                                    || gridRegenPreparing
                                                    || selectedEntityHasRunningImageJob
                                                    || (
                                                        derivedImageGenMode === 'regen' && isGridCropDerivedEntity(selectedEntity)
                                                            ? (!derivedGridRegenPlan?.ok || !gridRegenPromptFor(selectedEntity, derivedGridRegenPlan))
                                                            : !String(promptDrafts.cn || getEntityPromptByLang(selectedEntity, 'cn') || '').trim()
                                                    )
                                                }
                                                className="flex items-center space-x-2 bg-primary text-black px-6 py-2 rounded-lg font-bold hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
                                            >
                                                {generating || gridRegenPreparing || selectedEntityHasRunningImageJob ? (
                                                    <RefreshCw className="animate-spin" size={18} />
                                                ) : (
                                                    <Wand2 size={18} />
                                                )}
                                                <span>
                                                    {(generating || gridRegenPreparing || selectedEntityHasRunningImageJob)
                                                        ? t('生成中...', 'Generating...')
                                                        : (derivedImageGenMode === 'regen' && isGridCropDerivedEntity(selectedEntity)
                                                            ? t('重生修正', 'Regen from cell')
                                                            : t('生成图片', 'Generate Image'))}
                                                </span>
                                            </button>
                                        </div>

                                        <div className="mt-4 rounded-lg border border-white/10 bg-black/20 p-3 space-y-3">
                                            <div className="flex items-center justify-between gap-2">
                                                <div>
                                                    <div className="text-[11px] font-bold uppercase tracking-[0.14em] text-white/70">{t('生成历史', 'Generation History')}</div>
                                                    <div className="text-[11px] text-muted-foreground">{t('显示该主体最近的生图与重构结果。', 'Recent subject image and reconstruction results for this subject.')}</div>
                                                </div>
                                                <button
                                                    type="button"
                                                    onClick={() => fetchSubjectGenerationHistory(selectedEntity)}
                                                    disabled={subjectGenerationHistoryLoading || !selectedEntity?.id}
                                                    className="inline-flex items-center gap-1 rounded border border-white/10 bg-white/5 px-2 py-1 text-[11px] text-white/80 hover:bg-white/10 disabled:opacity-50"
                                                >
                                                    <RefreshCw className={subjectGenerationHistoryLoading ? 'animate-spin' : ''} size={12} />
                                                    {t('刷新', 'Refresh')}
                                                </button>
                                            </div>
                                            {subjectGenerationHistoryLoading ? (
                                                <div className="flex items-center justify-center gap-2 rounded border border-dashed border-white/10 px-3 py-6 text-xs text-muted-foreground">
                                                    <Loader2 className="h-4 w-4 animate-spin" />
                                                    {t('正在加载主体生成历史...', 'Loading subject generation history...')}
                                                </div>
                                            ) : subjectGenerationHistory.length === 0 ? (
                                                <div className="rounded border border-dashed border-white/10 px-3 py-6 text-center text-xs text-muted-foreground">
                                                    {t('该主体还没有生成历史。', 'No generation history for this subject yet.')}
                                                </div>
                                            ) : (
                                                <div className="space-y-2 max-h-64 overflow-y-auto pr-1 custom-scrollbar">
                                                    {subjectGenerationHistory.map((item) => {
                                                        const itemId = String(item?.job_id || item?.id || Math.random()).trim();
                                                        const status = String(item?.status || '').trim().toLowerCase();
                                                        const canPreview = Boolean(item?.resultUrl);
                                                        const createdText = item?.created_at ? new Date(item.created_at).toLocaleString() : '-';
                                                        const isDeleting = subjectGenerationHistoryDeletingId === itemId;
                                                        return (
                                                            <div key={itemId} className="rounded-lg border border-white/10 bg-black/30 p-2.5">
                                                                <div className="flex gap-3">
                                                                    <div className="h-16 w-16 shrink-0 overflow-hidden rounded-md border border-white/10 bg-black/40 flex items-center justify-center">
                                                                        {canPreview ? (
                                                                            <SafeImage src={item.resultUrl} className="h-full w-full object-cover" fallback={<ImageIcon className="h-5 w-5 opacity-40" />} />
                                                                        ) : (
                                                                            <ImageIcon className="h-5 w-5 opacity-40" />
                                                                        )}
                                                                    </div>
                                                                    <div className="min-w-0 flex-1 space-y-1">
                                                                        <div className="flex items-start justify-between gap-2">
                                                                            <div className="min-w-0">
                                                                                <div className="truncate text-sm font-semibold text-white">{item.displayLabel}</div>
                                                                                <div className="text-[11px] text-muted-foreground truncate">{item.subjectName || selectedEntity?.name || '-'}</div>
                                                                            </div>
                                                                            <span className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${status === 'completed' ? 'bg-emerald-500/15 text-emerald-200' : status === 'failed' ? 'bg-red-500/15 text-red-200' : status === 'canceled' ? 'bg-slate-500/20 text-slate-200' : 'bg-amber-500/15 text-amber-100'}`}>
                                                                                {status || 'unknown'}
                                                                            </span>
                                                                        </div>
                                                                        <div className="flex items-center gap-2 text-[11px] text-muted-foreground flex-wrap">
                                                                            <span>{createdText}</span>
                                                                            {item.model && (
                                                                                <span className="flex items-center gap-1">
                                                                                    <Cpu size={10} className="opacity-50" />
                                                                                    <span className="opacity-80 max-w-[100px] truncate" title={item.model}>{item.model}</span>
                                                                                </span>
                                                                            )}
                                                                            {item.duration && (
                                                                                <span className="flex items-center gap-1">
                                                                                    <Timer size={10} className="opacity-50" />
                                                                                    <span className="opacity-80">{Number(item.duration).toFixed(1)}s</span>
                                                                                </span>
                                                                            )}
                                                                        </div>
                                                                        <div className="flex flex-wrap items-center gap-2 pt-1">
                                                                            <button
                                                                                type="button"
                                                                                onClick={() => canPreview && updateEntityImage(item.resultUrl, true, selectedEntity, { skipAnalyze: true })}
                                                                                disabled={!canPreview}
                                                                                className="inline-flex items-center gap-1 rounded border border-white/10 bg-white/5 px-2 py-1 text-[11px] text-white/80 hover:bg-white/10 disabled:opacity-40"
                                                                            >
                                                                                <ImageIcon size={12} />
                                                                                {t('设为当前', 'Use Result')}
                                                                            </button>
                                                                            <button
                                                                                type="button"
                                                                                onClick={() => canPreview && window.open(getFullUrl(item.resultUrl), '_blank', 'noopener,noreferrer')}
                                                                                disabled={!canPreview}
                                                                                className="inline-flex items-center gap-1 rounded border border-white/10 bg-white/5 px-2 py-1 text-[11px] text-white/80 hover:bg-white/10 disabled:opacity-40"
                                                                            >
                                                                                <LinkIcon size={12} />
                                                                                {t('查看', 'Open')}
                                                                            </button>
                                                                            <button
                                                                                type="button"
                                                                                onClick={() => handleDeleteSubjectGenerationHistoryItem(item)}
                                                                                disabled={isDeleting}
                                                                                className="inline-flex items-center gap-1 rounded border border-red-400/20 bg-red-500/10 px-2 py-1 text-[11px] text-red-100 hover:bg-red-500/20 disabled:opacity-50"
                                                                            >
                                                                                {isDeleting ? <Loader2 className="animate-spin" size={12} /> : <Trash2 size={12} />}
                                                                                {isDeleting ? t('删除中', 'Deleting') : t('删除记录', 'Delete Record')}
                                                                            </button>
                                                                        </div>
                                                                    </div>
                                                                </div>
                                                            </div>
                                                        );
                                                    })}
                                                </div>
                                            )}
                                        </div>
                                        
                                    </div>
                                )}
                            </div>
                        </motion.div>
                    </div>
                        );
                    })()
                )}
            </AnimatePresence>
            
            <MediaPickerModal 
                isOpen={pickerConfig.isOpen}
                onClose={() => setPickerConfig(prev => ({ ...prev, isOpen: false }))}
                onSelect={(url, type, selectedItems) => {
                    if (pickerConfig.callback) pickerConfig.callback(url, type, selectedItems);
                    setPickerConfig(prev => ({ ...prev, isOpen: false }));
                }}
                projectId={projectId}
                context={{
                    ...(pickerConfig.context || {}),
                    disableShotFilter: true,
                    defaultSecondaryKind: 'entity',
                }}
                entities={allEntities}
                episodeId={currentEpisode?.id}
                uiLang={uiLang}
            />

            {/* History Modal */}
            {showHistoryModal && (
                <div className="fixed inset-0 z-[60] bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
                    <div className="bg-[#1a1b1e] rounded-xl border border-white/10 w-full max-w-lg flex flex-col max-h-[80vh] overflow-hidden shadow-2xl">
                        <div className="flex items-center justify-between p-4 border-b border-white/10 bg-[#25262b]">
                            <h3 className="font-bold text-white flex items-center gap-2">
                                <History size={16} className="text-primary" />
                                {t('实体历史', 'Entity History')}
                            </h3>
                            <button onClick={() => setShowHistoryModal(false)} className="text-white/50 hover:text-white/90 transition-colors bg-white/5 hover:bg-white/10 p-1.5 rounded">
                                <X size={16} />
                            </button>
                        </div>
                        <div className="p-4 overflow-y-auto w-full">
                            {historyLoading ? (
                                <div className="py-8 flex justify-center"><Loader2 className="animate-spin text-white/50" /></div>
                            ) : historyList.length === 0 ? (
                                <div className="py-8 text-center text-white/40 text-sm">
                                    {t('暂无历史记录。', 'No history records found.')}
                                </div>
                            ) : (
                                <div className="space-y-3">
                                    {historyList.map(h => (
                                        <div key={h.id} className="p-3 bg-white/5 rounded-lg border border-white/10 flex items-center justify-between">
                                            <div className="text-xs text-white/70">
                                                <div className="font-medium text-white mb-0.5">{h.remark || t('普通快照', 'Snapshot')}</div>
                                                <div>{h.created_at ? new Date(h.created_at).toLocaleString() : ''}</div>
                                            </div>
                                            <button 
                                                onClick={() => handleRestoreHistory(h.id)}
                                                className="px-2.5 py-1 bg-primary text-white text-xs font-semibold rounded hover:bg-primary/90"
                                            >
                                                {t('恢复到此版本', 'Restore')}
                                            </button>
                                        </div>
                                    ))}
                                </div>
                            )}
                        </div>
                    </div>
                </div>
            )}
            <DeletionTrashModal
                open={trashModalOpen}
                onClose={() => setTrashModalOpen(false)}
                projectId={projectId}
                uiLang={uiLang}
                onRestored={() => loadEntities()}
            />
            {assetRefPreview?.url ? (
                <div
                    className="fixed inset-0 z-[80] flex items-center justify-center bg-black/85 p-6"
                    onClick={() => setAssetRefPreview(null)}
                >
                    <button
                        type="button"
                        onClick={() => setAssetRefPreview(null)}
                        className="absolute top-4 right-4 rounded-full bg-black/60 p-2 text-white hover:bg-black/80"
                        title={t('关闭', 'Close')}
                    >
                        <X size={18} />
                    </button>
                    <img
                        src={getFullUrl(assetRefPreview.url)}
                        alt={assetRefPreview.name || ''}
                        className="max-h-[90vh] max-w-[92vw] object-contain"
                        onClick={(event) => event.stopPropagation()}
                    />
                    {assetRefPreview.name ? (
                        <div className="absolute bottom-6 left-1/2 max-w-[80vw] -translate-x-1/2 truncate rounded bg-black/70 px-3 py-1 text-sm text-white">
                            {assetRefPreview.name}
                        </div>
                    ) : null}
                </div>
            ) : null}
        </div>
    );
};

