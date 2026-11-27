# Lost Object Finder – AI Recovery Analysis

## Supported Detection Modes & Honest Model Capabilities

Lost Object Finder (`Analysis -> Lost Object Finder`) inspects underwater video footage (`MP4`, `MOV`, `AVI`, `MKV`, `WEBM`) frame-by-frame or with adaptive frame sampling to locate a specific target object.

### 1. Active Model (`MBARI / FathomNet YOLOv8x`)
Currently supported classes exposed directly from the loaded weights:
`trash`, `eel`, `rov`, `starfish`, `fish`, `crab`, `plant`, `animal_misc`, `shells`, `bird`, `shark`, `jellyfish`, `ray`.

Targets such as **Trash / Dropped Debris** (`trash`), **Underwater Drone / ROV** (`rov`), and **Shell / Pearl Shell** (`shells`) run directly via real YOLOv8 inference.

### 2. Unsupported Personal Items Without Reference Image / Custom Weights
The default MBARI / FathomNet underwater model was NOT trained on personal jewelry or everyday lost items (`Gold Chain`, `Silver Chain`, `Ring`, `Bracelet`, `Necklace`, `Watch`, `Earrings`, `Key`, `Smartphone`, `Wallet`, `Sunglasses`, `Camera`, `Metal Object`, `Coin`).

When an unsupported target is requested **without** a reference photo or compatible custom `.pt` weights:
- The backend **refuses to fabricate boxes or scores** (`HTTP 422`), informing the user transparently.

### 3. Reference-Image Visual Similarity Mode
When the user uploads a reference photo (`JPG`, `PNG`, `WEBP`) of their lost object alongside the underwater video:
- `ReferenceVisualMatcher` performs multi-scale normalized cross-correlation (`TM_CCOEFF_NORMED`), HSV 2D color histogram Bhattacharyya comparison, and ORB descriptor matching across optionally underwater-enhanced video frames.
- Only genuine visual matches exceeding the confidence/similarity threshold are reported, tracked, and ranked.

### 4. Included Dataset & Training Custom Lost-Object YOLO Weights
The repository includes a ready-to-use 14-class YOLO dataset under `datasets/lost_objects/` (plus `datasets/underwater_waste/` and `datasets/samples/`), generated cleanly via `backend/scripts/prepare_datasets.py`:

1. **Pre-populated Dataset**:
   - `datasets/lost_objects/` contains `train`, `val`, and `test` image/label splits covering all 14 classes in `backend/training/lost_objects_dataset.yaml`.
   - `datasets/samples/` provides ready-to-upload test media (`underwater_lost_ring_search.mp4`, `ring_reference.png`, `key_reference.png`, `underwater_waste_sample.jpg`).
   - To expand the dataset with more samples from Hugging Face:
     ```bash
     python backend/scripts/prepare_datasets.py --waste-limit 150 --lost-per-class 25
     ```
2. **Fine-tune YOLOv8**:
   ```bash
   yolo detect train data=backend/training/lost_objects_dataset.yaml model=yolov8m.pt epochs=80 imgsz=640
   ```
3. Copy `runs/detect/train/weights/best.pt` into `backend/weights/lost_objects_custom.pt`.
4. Open **Settings** -> **Custom Weights Path**, enter `lost_objects_custom.pt`, and reload weights. Lost Object Finder automatically reads `model.names` from the active `.pt` model and unlocks direct detection for those custom classes.
