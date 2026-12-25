# 智慧停車場模擬系統

使用 Python、OpenCV 與 Tesseract-OCR 模擬車輛進出、阻擋重複入場／不在場出場與計費。

## 執行方式
1. 安裝套件：`pip install opencv-python pytesseract`
2. 安裝 Windows 版 Tesseract-OCR 並確認 `tesseract_cmd` 路徑
3. 執行：`python car.py`

## 功能與備案
- 字典 `parking_lot` 管理在場車輛與進場時間
- 鏡頭鏡像預覽、ROI 對齊框與 OCR 前處理
- 支援鍵盤輸入、隨機模擬，以及鏡頭辨識失敗時的空白鍵 Demo 救援
