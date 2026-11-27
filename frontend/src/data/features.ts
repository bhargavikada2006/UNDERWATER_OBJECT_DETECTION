import type { NavPageId } from '../context/AppContext';

export interface FeatureMeta {
  id: NavPageId;
  title: string;
  section: 'Overview' | 'Detection' | 'Analysis' | 'Intelligence' | 'Awareness' | 'System';
  image: string;
  shortDesc: string;
  accent: string;
}

export interface FeatureGuideEntry {
  key: string;
  targetPage: NavPageId;
  title: string;
  category: 'Detection' | 'Analysis' | 'Intelligence' | 'Voice & System';
  image?: string;
  summary: string;
  steps: [string, string, string];
  outputs: string[];
}

export const FEATURES: FeatureMeta[] = [
  {
    id: 'image-detection',
    title: 'Image Detection',
    section: 'Detection',
    image: '/assets/feature-detect.jpg',
    shortDesc: 'Detect marine species and debris in photos with bounding boxes and pixel dimensions.',
    accent: '#00D5FF',
  },
  {
    id: 'video-detection',
    title: 'Video Detection',
    section: 'Detection',
    image: '/assets/feature-video.jpg',
    shortDesc: 'Stream underwater video frame-by-frame with IoU multi-object tracking and MP4 export.',
    accent: '#00E0B8',
  },
  {
    id: 'batch-processing',
    title: 'Batch Processing',
    section: 'Detection',
    image: '/assets/feature-batch.jpg',
    shortDesc: 'Upload multiple underwater photos into a real background queue with deduplication and retry.',
    accent: '#38BDF8',
  },
  {
    id: 'image-enhancement',
    title: 'Image Enhancement',
    section: 'Analysis',
    image: '/assets/feature-enhance.jpg',
    shortDesc: 'Restore red-channel color, clarity, and contrast in hazy footage and compare detections.',
    accent: '#00E0B8',
  },
  {
    id: 'lost-object-finder',
    title: 'Lost Object Finder',
    section: 'Analysis',
    image: '/assets/feature-scene.jpg',
    shortDesc: 'Search underwater video for lost items with timestamp detection, object tracking, and evidence export.',
    accent: '#00E0B8',
  },
  {
    id: 'spatial-analysis',
    title: 'Spatial Analysis',
    section: 'Analysis',
    image: '/assets/feature-spatial.jpg',
    shortDesc: 'Map object positions across 3×3 or 4×4 grids with real Gaussian density heatmaps.',
    accent: '#00D5FF',
  },
  {
    id: 'pollution-monitoring',
    title: 'Pollution Monitoring',
    section: 'Analysis',
    image: '/assets/feature-pollution.jpg',
    shortDesc: 'Quantify plastic and marine debris counts, relative area coverage, and spatial hotspots.',
    accent: '#FF5C68',
  },
  {
    id: 'image-comparison',
    title: 'Image Comparison',
    section: 'Analysis',
    image: '/assets/feature-compare.jpg',
    shortDesc: 'Compare two underwater scenes side-by-side with ORB alignment and class delta metrics.',
    accent: '#FFB547',
  },
  {
    id: 'history',
    title: 'Detection History & Explorer',
    section: 'Intelligence',
    image: '/assets/feature-history.jpg',
    shortDesc: 'Search, filter, inspect individual bounding boxes, or bulk-delete saved survey sessions.',
    accent: '#00E0B8',
  },
  {
    id: 'aqua-awareness',
    title: 'AquaAwareness',
    section: 'Awareness',
    image: '/assets/awareness/lionfish.jpg',
    shortDesc: 'Visual guide to dangerous marine beings with automatic harmful/dangerous detection alerts.',
    accent: '#FF5C68',
  },
];

export const FEATURE_BY_ID: Partial<Record<NavPageId, FeatureMeta>> = Object.fromEntries(
  FEATURES.map((f) => [f.id, f]),
);

export const FEATURE_GUIDE_ITEMS: FeatureGuideEntry[] = [
  {
    key: 'image-detection',
    targetPage: 'image-detection',
    title: 'Single Image Object Detection',
    category: 'Detection',
    image: '/assets/feature-detect.jpg',
    summary:
      'Runs real YOLOv8 inference on JPG, PNG, or WEBP underwater images, returning bounding boxes, confidence levels, pixel measurements, relative coverage area, and optional scale calibration.',
    steps: [
      'Drop or upload an underwater photo and set confidence/IoU thresholds.',
      'Click Analyze Image to inspect boxes interactively and filter visible detections.',
      'Listen to the automatic voice readout or export Annotated PNG, CSV, and JSON.',
    ],
    outputs: ['Annotated Image', 'CSV / JSON', 'Pixel Area & Confidence'],
  },
  {
    key: 'video-detection',
    targetPage: 'video-detection',
    title: 'Video Detection & Multi-Object Tracking',
    category: 'Detection',
    image: '/assets/feature-video.jpg',
    summary:
      'Streams MP4, MOV, AVI, MKV, or WEBM clips frame-by-frame in the background with configurable frame stride and IoU-based track estimation.',
    steps: [
      'Upload a video clip and adjust frame stride and confidence settings.',
      'Track live progress, FPS, and ETA in real time without freezing the UI.',
      'Scrub frames on the annotated MP4 player and export detection or tracking CSVs.',
    ],
    outputs: ['Annotated H.264 MP4', 'Estimated Track Counts', 'Tracking CSV'],
  },
  {
    key: 'batch-processing',
    targetPage: 'batch-processing',
    title: 'Queued Batch Image Processing',
    category: 'Detection',
    image: '/assets/feature-batch.jpg',
    summary:
      'Handles multi-image underwater surveys through a persistent background queue with SHA-256 duplicate protection, per-file validation, cancellation, and retry for failed items.',
    steps: [
      'Select or drop up to 50 images, previewing, removing, or replacing staged files.',
      'Start the batch queue and watch per-image statuses update live.',
      'Inspect any completed item or export Batch CSV and a full ZIP archive.',
    ],
    outputs: ['Background Queue', 'Batch CSV Summary', 'Annotated ZIP Bundle'],
  },
  {
    key: 'image-enhancement',
    targetPage: 'image-enhancement',
    title: 'Optical Image Enhancement',
    category: 'Analysis',
    image: '/assets/feature-enhance.jpg',
    summary:
      'Corrects underwater blue-green absorption using gray-world white balance, red-channel recovery, CLAHE contrast, dehazing, denoising, and sharpening.',
    steps: [
      'Pick a reef/water preset or fine-tune enhancement sliders with live undo.',
      'Inspect before/after visibility metrics with an interactive comparison slider.',
      'Run detection on Original vs. Enhanced side-by-side or save the result.',
    ],
    outputs: ['Before/After Metrics', 'Detect Comparison', 'Enhanced PNG'],
  },
  {
    key: 'lost-object-finder',
    targetPage: 'lost-object-finder',
    title: 'Lost Object Finder — AI Recovery Analysis',
    category: 'Analysis',
    image: '/assets/feature-scene.jpg',
    summary:
      'Analyzes underwater video footage to locate a target item via active/custom YOLO classes or Reference-Image visual similarity matching, extracting timestamps, tracked paths, best detection frames, and evidence reports.',
    steps: [
      'Choose a predefined target or enter a custom object (optionally attach a reference photo).',
      'Upload underwater MP4/MOV/AVI footage and run adaptive frame analysis with optional enhancement.',
      'Jump directly to detected timestamps on the timeline, inspect zoomed crops, and download evidence.',
    ],
    outputs: ['Best Detection Frame', 'Interactive Timeline', 'Recovery Report (HTML/CSV)'],
  },
  {
    key: 'spatial-analysis',
    targetPage: 'spatial-analysis',
    title: 'Spatial Zones & Density Heatmaps',
    category: 'Analysis',
    image: '/assets/feature-spatial.jpg',
    summary:
      'Maps actual bounding-box centers across 3×3 or 4×4 spatial regions and renders real Gaussian density, category, or class-specific heatmaps.',
    steps: [
      'Select any analyzed image or video record (or click Remove to delete it).',
      'Toggle 3×3 or 4×4 grid mode, confidence slider, and class filters.',
      'Click grid cells to isolate objects by zone and export Heatmap PNG or Spatial CSV.',
    ],
    outputs: ['Gaussian Heatmap PNG', '3×3 / 4×4 Zone Grid', 'Spatial CSV'],
  },
  {
    key: 'pollution-monitoring',
    targetPage: 'pollution-monitoring',
    title: 'Marine Pollution & Waste Intelligence',
    category: 'Analysis',
    image: '/assets/feature-pollution.jpg',
    summary:
      'Tracks model-supported waste detections honestly without inventing unsupported debris types, calculating waste share, image coverage percentages, and spatial hotspots.',
    steps: [
      'View global waste trends and hotspots across all analyzed sessions.',
      'Select a polluted record to inspect bounding-box coverage and heatmaps.',
      'Export Waste CSV reports or remove unwanted records directly from the panel.',
    ],
    outputs: ['Waste Share Metrics', 'Spatial Hotspots', 'Waste CSV'],
  },
  {
    key: 'image-comparison',
    targetPage: 'image-comparison',
    title: 'Image Comparison & Change Analysis',
    category: 'Analysis',
    image: '/assets/feature-compare.jpg',
    summary:
      'Compares two uploaded or saved underwater scenes with the same YOLO model, computing per-class count deltas, confidence shifts, area differences, and optional ORB alignment.',
    steps: [
      'Upload Image A and Image B (or pick two existing records from History).',
      'Optionally enable structural alignment before running dual inference.',
      'Explore side-by-side or slider overlays and class delta breakdowns.',
    ],
    outputs: ['Class Delta Chart', 'Aligned Overlay Slider', 'Summary TXT'],
  },
  {
    key: 'history',
    targetPage: 'history',
    title: 'Detection History & Smart Object Explorer',
    category: 'Intelligence',
    image: '/assets/feature-history.jpg',
    summary:
      'Provides a searchable, sortable, paginated archive of every analysis session plus a Smart Object Explorer to filter and inspect individual bounding boxes across all files.',
    steps: [
      'Search sessions by filename or switch to the Smart Object Explorer tab.',
      'Filter individual objects by class, size, confidence, region, or track ID.',
      'Reopen sessions into Spatial/Image viewers or multi-delete with disk cleanup.',
    ],
    outputs: ['Multi-Delete Cleanup', 'Object Inventory CSV', 'Instant Reopen'],
  },
  {
    key: 'voice-read-aloud',
    targetPage: 'settings',
    title: 'Voice Read-Aloud After Detection',
    category: 'Voice & System',
    summary:
      'Uses the browser Web Speech API to automatically announce object counts, top detections, estimated video tracks, and marine waste alerts right when inference completes.',
    steps: [
      'Keep Voice On active in the top bar (or toggle Auto Read-Aloud in Settings).',
      'Run Image, Video, Batch, Comparison, or Enhancement analysis normally.',
      'Click Speaking · Stop in the header or Read Aloud on results to replay/stop.',
    ],
    outputs: ['Hands-Free Audio Readout', 'Adjustable Speed (0.7×–1.5×)', 'One-Click Mute'],
  },
  {
    key: 'settings-about',
    targetPage: 'settings',
    title: 'Model Controls, Quality Bands & Scope Transparency',
    category: 'Voice & System',
    summary:
      'Configures live confidence/IoU thresholds, high/medium/low confidence quality bands, catalog or custom YOLO weights, CPU/GPU preference, and honest unsupported-class transparency.',
    steps: [
      'Adjust default thresholds, upload ceilings, theme, or reduced motion settings.',
      'Run a diagnostic Model Health Check or switch verified catalog weights.',
      'Inspect About & Model Scope anytime to verify exact supported weight classes.',
    ],
    outputs: ['Persisted Settings', 'Model Health Check', 'Honest Weight Matrix'],
  },
  {
    key: 'aqua-awareness',
    targetPage: 'aqua-awareness',
    title: 'AquaAwareness — Dangerous Marine Beings',
    category: 'Voice & System',
    image: '/assets/awareness/lionfish.jpg',
    summary:
      'Catalogs 10 venomous and dangerous marine species with verified reference photos and triggers Harmful/Dangerous visual + voice alerts during image and video detection.',
    steps: [
      'Browse photos, hazards, and first-aid precautions for 10 dangerous marine animals.',
      'Upload images or videos normally — flagged classes (shark, jellyfish, ray, eel, shells) trigger alerts.',
      'Listen to automatic Dangerous / Harmful warnings read aloud during inference.',
    ],
    outputs: ['Hazard Alerts Banner', 'Spoken Danger Warning', '10 Species Visual Guide'],
  },
  {
    key: 'aquasafe-map',
    targetPage: 'aquasafe-map',
    title: 'AquaSafe Map — Real-World Marine Risk Map',
    category: 'Voice & System',
    image: '/assets/feature-spatial.jpg',
    summary:
      'Interactive Leaflet map aggregating verified OBIS, OBIS-HAB, NOAA NCEI Microplastics, and NOAA IncidentNews oil/chemical spill datasets across Andhra Pradesh, India, and global waters.',
    steps: [
      'Select Andhra Pradesh, Bay of Bengal, India, or search any beach/city worldwide.',
      'Filter 10 hazard layers, red/green/yellow risk zones, and date ranges.',
      'Click any marker or zone circle to inspect measured values, scientific sources, and precautions.',
    ],
    outputs: ['Interactive Leaflet Clusters', 'Red/Green/Unknown Zones', 'Verified Source Attribution'],
  },
];
