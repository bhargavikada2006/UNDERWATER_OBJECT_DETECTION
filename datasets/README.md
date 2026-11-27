# AquaVision AI Datasets

This directory contains ready-to-train, YOLO-formatted underwater datasets and sample media for **AquaVision AI**.

## 1. `underwater_waste/` (`backend/training/underwater_waste_dataset.yaml`)
- **Source**: [`ninditya/aquasense-waste-detection-dataset`](https://huggingface.co/datasets/ninditya/aquasense-waste-detection-dataset)
- **Classes**: `0: trash`
- **Total Images**: 60 ({'train': 39, 'val': 12, 'test': 9})

## 2. `lost_objects/` (`backend/training/lost_objects_dataset.yaml`)
- **Sources**:
  - Real jewelry (`ring`, `bracelet`, `necklace`, `earrings`, `gold_chain`, `silver_chain`): [`bzcasper/ai-tool-pool-jewelry-vision`](https://huggingface.co/datasets/bzcasper/ai-tool-pool-jewelry-vision) (CC BY 4.0) composited onto underwater backdrops with exact YOLO bounding boxes.
  - Real keys (`key`, `metal_object`): [`regeciovad/key-detection-training-images`](https://huggingface.co/datasets/regeciovad/key-detection-training-images) (images + ground-truth masks) composited onto underwater backdrops.
  - Everyday lost items (`watch`, `smartphone`, `wallet`, `sunglasses`, `camera`, `coin`): high-contrast underwater-tinted renders with exact YOLO bounding boxes.
- **Total Images**: 140 across 14 classes ({'train': 84, 'val': 28, 'test': 28})

## 3. `samples/`
Ready-to-upload test media for the UI:
- `underwater_lost_ring_search.mp4` + `ring_reference.png` (for **Lost Object Finder** Reference-Image Search)
- `key_reference.png`
- `underwater_waste_sample.jpg` (for **Image Detection**)

## Training & Scaling Up
Run from the repository root (`Aqua Vision AI/`):

```powershell
# Scale up dataset counts (optional)
python backend/scripts/prepare_datasets.py --waste-limit 150 --lost-per-class 25

# Train Lost Object Finder custom YOLOv8 weights
yolo detect train data=backend/training/lost_objects_dataset.yaml model=yolov8n.pt epochs=50 imgsz=640

# Validate Underwater Waste dataset
yolo detect val data=backend/training/underwater_waste_dataset.yaml model=backend/weights/trash_mbari_09072023_640imgsz_50epochs_yolov8.pt imgsz=640
```
