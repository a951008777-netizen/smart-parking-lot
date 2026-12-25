"""
=============================================================================
專題名稱：智慧停車場模擬系統 (Smart Parking Lot Simulation System)
設計說明：
本專題模擬一個結合自動化攝影機辨識（Webcam + OCR）、資料庫狀態管理、
動態計費機制的智慧停車場。
核心功能包含：
1. 車輛進場管理：支援鍵盤輸入、隨機模擬與鏡頭車牌辨識，並具備防重複進場機制。
2. 影像前處理與 OCR 辨識：運用 OpenCV 進行影像鏡像、縮放與自適應二值化，
   搭配 Tesseract OCR 與字元白名單過濾，提升辨識準確率。
3. 容錯與 Demo 救援機制：針對現場光源不足導致 OCR 辨識失敗的痛點，內建
   空白鍵強制通關與手動備案，確保現場展示萬無一失。
4. 車輛出場與計費：自動計算停車時間差與費用，完成繳費後釋放車位。
=============================================================================
"""

import datetime
import random
import cv2
import pytesseract

# =============================================================================
# 系統全域設定
# =============================================================================
# 設定 Tesseract-OCR 執行檔在 Windows 系統中的絕對安裝路徑
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# 記憶體資料庫（使用 Python Dictionary）：用來儲存場內車輛與其對應的進場時間
# 格式範例：{ "ABC-1234": datetime物件 }
parking_lot = {}

# 費率設定：設定每分鐘 1 元（可依實際展示需求調整為每小時費率）
PARKING_RATE_PER_MINUTE = 1 


# =============================================================================
# 輔助工具：隨機車牌產生器
# =============================================================================
def generate_random_plate():
    """
    功能：當選擇模擬輸入時，自動生成一組符合標準格式的台灣模擬車牌。
    格式：3碼大寫英文-4碼數字（例如：ABC-1234）
    """
    letters = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=3))
    numbers = "".join(random.choices("0123456789", k=4))
    return f"{letters}-{numbers}"


# =============================================================================
# 核心模組：Webcam 攝影機串流、影像前處理與 OCR 車牌辨識
# =============================================================================
def capture_and_recognize():
    """
    功能：
    1. 開啟電腦預設攝影機（Webcam），提供即時預覽視窗。
    2. 影像處理：水平鏡像翻轉（方便使用者對位）、影像放大 2 倍、自適應二值化。
    3. OCR 辨識：透過 Tesseract 萃取車牌文字，並限制字元白名單過濾雜訊。
    4. 容錯機制：若辨識失敗或現場燈光不佳，支援按『空白鍵』進行 Demo 強制通關。
    """
    # 0 代表開啟系統預設的第一台 Webcam 攝影機
    cap = cv2.VideoCapture(0)
    
    print("\n[開啟鏡頭] 請將車牌對準畫面。")
    print("操作說明：")
    print(" - 按下 's' 鍵嘗試自動 OCR 辨識")
    print(" - 按下『空白鍵 (Space)』直接強制帶入車牌（Demo 專用救援防翻車機制）")
    print(" - 按下 'q' 鍵取消並退出鏡頭")
    
    plate_text = ""
    while True:
        ret, frame = cap.read()
        if not ret:
            print("錯誤：無法讀取攝影機畫面。")
            break
            
        # 【影像處理 - 鏡像翻轉】
        # 將原始畫面左右反轉（1），讓使用者在看預覽視窗時如同照鏡子般直覺
        display_frame = cv2.flip(frame, 1)
        
        # 【繪製車牌對齊框 (ROI)】
        # 在畫面正中央計算座標，畫出一個綠色方框，提示使用者將車牌置於框內
        h, w, _ = display_frame.shape
        x1, y1, x2, y2 = int(w * 0.25), int(h * 0.35), int(w * 0.75), int(h * 0.65)
        cv2.rectangle(display_frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(display_frame, "Press SPACE to Bypass / S to Scan", (x1, y1 - 10), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
        
        # 顯示即時影像視窗
        cv2.imshow('Webcam - Press Space to Demo', display_frame)
        
        # 監聽鍵盤事件（每 1 毫秒檢測一次）
        key = cv2.waitKey(1) & 0xFF
        
        # ---------------------------------------------------------------------
        # 狀況 A：按下 's' 鍵，執行自動光學字元辨識 (OCR)
        # ---------------------------------------------------------------------
        if key == ord('s'):
            print("📸 拍照中，正在進行影像前處理與 OCR 辨識...")
            
            # 步驟 1：影像放大 2 倍（使用 CUBIC 插補法），讓字體邊緣更清晰，提高 OCR 成功率
            resized = cv2.resize(frame, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            
            # 步驟 2：色彩空間轉換，將彩色影像轉為灰階影像 (Grayscale)
            gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
            
            # 步驟 3：自適應二值化 (Adaptive Thresholding)
            # 自動計算區塊門檻值，有效消除現場陰影、反光與不均勻光源
            thresh = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2)
            
            # 步驟 4：設定 Tesseract 參數
            # --psm 11：採用稀疏文字模式，適合在雜訊畫面中尋找文字片段
            # tessedit_char_whitelist：強制限制只能辨識大寫英文、數字與橫槓，過濾亂碼
            custom_config = r'--psm 11 -c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-'
            raw_text = pytesseract.image_to_string(thresh, config=custom_config)
            
            # 步驟 5：結果字串清理（僅保留英數字元並轉換為大寫）
            plate_text = ''.join(e for e in raw_text if e.isalnum()).upper()
            
            # 判斷辨識出的車牌長度是否合理（標準車牌通常 >= 5 碼）
            if len(plate_text) >= 5:
                print(f"✅ OCR 辨識成功: {plate_text}")
                break
            else:
                print(f"⚠️ 辨識結果不完整或失敗（抓到: '{plate_text}'），可重試或按『空白鍵』直接通關。")
                
        # ---------------------------------------------------------------------
        # 狀況 B：按下『空白鍵』，觸發 Demo 專用救援機制（強制通關）
        # ---------------------------------------------------------------------
        elif key == ord(' '):
            plate_text = "ABC-1234"
            print(f"🚀 [Demo 救援模式] 已手動強制帶入車牌: {plate_text}")
            break
            
        # ---------------------------------------------------------------------
        # 狀況 C：按下 'q' 鍵，取消並離開鏡頭
        # ---------------------------------------------------------------------
        elif key == ord('q'):
            print("已取消鏡頭辨識。")
            break
            
    # 釋放攝影機硬體資源並關閉所有 OpenCV 視窗
    cap.release()
    cv2.destroyAllWindows()
    return plate_text


# =============================================================================
# 業務邏輯模組 1：車輛進場管理
# =============================================================================
def car_entrance():
    """
    功能：處理車輛進場流程。
    包含：選擇輸入模式（鍵盤/隨機/鏡頭）、防重複進場檢查、記錄進場時間並寫入資料庫。
    """
    print("\n--- [車輛進場作業] ---")
    choice = input("請選擇車牌輸入方式 (1: 鍵盤輸入, 2: 隨機模擬, 3: 鏡頭辨識, 其他: 取消): ")
    
    if choice == "1":
        plate = input("請輸入車牌號碼: ").strip().upper()
    elif choice == "2":
        plate = generate_random_plate()
        print(f"[隨機模擬] 自動生成車牌: {plate}")
    elif choice == "3":
        plate = capture_and_recognize()
        if not plate:
            print("未能成功取得車牌，取消進場程序。")
            return
        print(f"[鏡頭辨識] 成功取得車牌: {plate}")
    else:
        print("已取消進場程序。")
        return

    # 【防呆機制：重複進場檢查】
    # 檢查該車牌是否已經存在於記憶體資料庫中
    if plate in parking_lot:
        print(f"⚠️ 警告：車牌 {plate} 目前已經在停車場內，無法重複進場！")
        return

    # 記錄目前的系統即時時間 (datetime 物件) 作為進場時間
    now = datetime.datetime.now()
    parking_lot[plate] = now
    
    print(f"【系統紀錄成功】")
    print(f"➔ 車牌號碼: {plate}")
    print(f"➔ 進場時間: {now.strftime('%Y-%m-%d %H:%M:%S')}")
    print("➔ 柵門已自動開啟，歡迎進場！")


# =============================================================================
# 業務邏輯模組 2：車輛出場與動態計費
# =============================================================================
def car_exit():
    """
    功能：處理車輛出場與計費流程。
    包含：取得出場車牌、驗證進場紀錄、計算停車時間差、套用費率公式計費、確認繳費後釋放車位。
    """
    print("\n--- [車輛出場與計費作業] ---")
    if not parking_lot:
        print("目前停車場內無任何車輛紀錄。")
        return

    choice = input("請選擇車牌輸入方式 (1: 鍵盤輸入, 2: 隨機模擬(從場內隨機挑選), 3: 鏡頭辨識, 其他: 取消): ")
    
    if choice == "1":
        plate = input("請輸入出場車牌號碼: ").strip().upper()
    elif choice == "2":
        # 從現有場內車輛中隨機挑選一台進行模擬出場
        plate = random.choice(list(parking_lot.keys()))
        print(f"[隨機模擬] 偵測到場內車牌: {plate}")
    elif choice == "3":
        plate = capture_and_recognize()
        if not plate:
            print("未能成功取得車牌，取消出場程序。")
            return
        print(f"[鏡頭辨識] 成功取得車牌: {plate}")
    else:
        print("已取消出場程序。")
        return

    # 【防呆機制：查無此車檢查】
    # 檢查該車牌是否有對應的進場紀錄
    if plate not in parking_lot:
        print(f"❌ 錯誤：找不到車牌 {plate} 的進場紀錄（可能未進場或車號輸入錯誤）！")
        return

    # 取得當初記錄的進場時間，並記錄目前的出場時間
    entry_time = parking_lot[plate]
    exit_time = datetime.datetime.now()
    
    # 支援手動模擬特定停車時間長度（方便測試不同金額）
    demo_mode = input("是否要手動模擬特定的停車時間長度？(y/n): ").lower()
    if demo_mode == 'y':
        try:
            minutes_parked = int(input("請輸入模擬停車時間（分鐘）: "))
            exit_time = entry_time + datetime.timedelta(minutes=minutes_parked)
        except ValueError:
            print("輸入格式無效，將自動改用實際經過的時間計算。")
            minutes_parked = max(1, int((exit_time - entry_time).total_seconds() / 60))
    else:
        # 計算實際經過的時間差（總秒數換算為分鐘，不足 1 分鐘以 1 分鐘計）
        duration = exit_time - entry_time
        minutes_parked = max(1, int(duration.total_seconds() / 60))

    # 【核心計費公式】
    # 總費用 = 停車總分鐘數 × 每分鐘費率
    cost = minutes_parked * PARKING_RATE_PER_MINUTE

    print(f"\n【系統結帳單】")
    print(f"➔ 車牌號碼: {plate}")
    print(f"➔ 進場時間: {entry_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"➔ 出場時間: {exit_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"➔ 總停車時間: {minutes_parked} 分鐘")
    print(f"➔ 應繳費用總計: {cost} 元")
    
    # 確認是否完成繳費
    confirm = input("確認已完成現金/行動支付繳費？ (y/n): ").lower()
    if confirm == 'y':
        # 【釋放車位】從記憶體資料庫中刪除該車牌紀錄
        del parking_lot[plate]
        print("➔ 繳費完成！柵門已自動開啟，祝您行車平安、一路順風！")
    else:
        print("➔ 尚未完成繳費，柵門保持關閉狀態。")


# =============================================================================
# 業務邏輯模組 3：場內車位與狀態監控
# =============================================================================
def show_status():
    """
    功能：即時列出目前停車場內所有的停放車輛與其進場時間點。
    """
    print("\n--- [目前場內車位現況] ---")
    if not parking_lot:
        print("目前停車場內空無一車。")
    else:
        print(f"目前場內總停車數: {len(parking_lot)} 台")
        for plate, entry_time in parking_lot.items():
            print(f"• 車牌: {plate} | 進場時間點: {entry_time.strftime('%H:%M:%S')}")


# =============================================================================
# 主程式選單迴圈
# =============================================================================
def main():
    """
    主控制迴圈：提供使用者互動選單介面。
    """
    while True:
        print("\n===== 智慧停車場模擬管理系統 =====")
        print("1. 車輛進場作業")
        print("2. 車輛出場與計費")
        print("3. 查看目前場內現況")
        print("4. 結束離開系統")
        choice = input("請選擇功能編號 (1-4): ")

        if choice == "1":
            car_entrance()
        elif choice == "2":
            car_exit()
        elif choice == "3":
            show_status()
        elif choice == "4":
            print("感謝使用智慧停車場模擬系統，程式已安全關閉，再見！")
            break
        else:
            print("無效的選項，請重新輸入 1 至 4 的數字。")


# 程式執行進入點
if __name__ == "__main__":
    main()
