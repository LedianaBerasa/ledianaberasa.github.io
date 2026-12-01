from ultralytics import YOLO

if __name__ == "__main__":
    model = YOLO("yolov8n.pt")
    model.train(
        data="deteksi-buah-kelapa-1/data.yaml",
        epochs=100,
        imgsz=640,
        batch=4,
        workers=0,
        patience=30,
        degrees=10,
        flipud=0.5
    )