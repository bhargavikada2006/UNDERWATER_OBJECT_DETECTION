# Underwater Model Evaluation

## Selected Primary Model
- **Catalog Key**: `mbari-fathomnet-yolov8x`
- **Source**: `narsimulujuntupally/trash-detector` on Hugging Face (`trash_mbari_09072023_640imgsz_50epochs_yolov8.pt`)
- **Architecture**: Ultralytics YOLOv8x (640px)
- **License**: `CC-BY-4.0`
- **Training Data**: MBARI / FathomNet underwater imagery combined with marine debris datasets (TACO, Trash-ICRA19, Deep Plastic).
- **Trained Classes (13)**: `trash`, `eel`, `rov`, `starfish`, `fish`, `crab`, `plant`, `animal_misc`, `shells`, `bird`, `shark`, `jellyfish`, `ray`.

## Secondary Lightweight Model
- **Catalog Key**: `yolov8m-marine-trash`
- **Source**: `Krishna-Jaiswal/yolov8m-marine-trash` (`yolov8m_marine_best.pt`)
- **License**: `MIT`
- **Focus**: Underwater plastic and marine debris detection.

## Dataset-Trained Lost Object Recovery Model
- **Catalog Key**: `lost-objects-yolov8n` (`backend/weights/lost_objects_custom.pt`)
- **Dataset**: `datasets/lost_objects/` (`backend/training/lost_objects_dataset.yaml`, 14 classes: `gold_chain`, `silver_chain`, `ring`, `bracelet`, `necklace`, `watch`, `earrings`, `key`, `smartphone`, `wallet`, `sunglasses`, `camera`, `metal_object`, `coin`)
- **Runtime Integration**: Runs both as a selectable catalog model and as an auxiliary lost-object head inside `UltralyticsUnderwaterAdapter.predict()`, paired with dataset visual prototypes (`backend/weights/dataset_clip_prototypes.pt`) inside `ClipSemanticObjectRefiner`.

## Honest Scope Notice
Classes outside the active model weights (such as scuba divers, shipwrecks, coral reefs, or boats unless included in custom `.pt` weights) are explicitly marked **Not in Weights** in the UI and are never simulated.
