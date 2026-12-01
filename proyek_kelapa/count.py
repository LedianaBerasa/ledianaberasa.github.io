import cv2
import csv
import os
import numpy as np
from datetime import datetime
from fpdf import FPDF
from ultralytics import YOLO

# ====== PENGATURAN ======
MODEL_PATH = "runs/detect/train-4/weights/best.pt"
VIDEO_PATH = "deteksi-buah-kelapa-1/video/videoKelapa.mp4"
OUTPUT_VIDEO = "hasil_hitung.mp4"
FOTO_AKHIR = "hasil_akhir.jpg"
CSV_STOK = "stok_gudang.csv"
JENIS = "MASUK"            # "MASUK" atau "KELUAR"
HITUNGAN_MANUAL = None     # isi angka hitungan manualmu, misalnya 48 (None = tidak dipakai)
ARAH = "vertical"
GARIS = 0.5
CONF = 0.25
IMGSZ = 640
SKIP = 2
HITUNG_AWAL = True
LEBAR_PROSES = 1280
# ========================


def buat_pdf(total, jenis, stok_awal, stok_akhir, waktu, durasi_proses):
    nama_pdf = f"laporan_stok_{waktu.strftime('%Y%m%d_%H%M%S')}.pdf"

    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    # judul
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "LAPORAN PENGHITUNGAN STOK KELAPA", new_x="LMARGIN",
             new_y="NEXT", align="C")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 7, "Deteksi dan Penghitungan Buah Kelapa dengan YOLOv8",
             new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(6)

    # ringkasan hasil
    baris = [
        ("Tanggal / waktu", waktu.strftime("%d-%m-%Y %H:%M:%S")),
        ("Video sumber", os.path.basename(VIDEO_PATH)),
        ("Model", os.path.basename(MODEL_PATH)),
        ("Jenis transaksi", jenis),
        ("Jumlah kelapa terhitung", f"{total} buah"),
        ("Stok sebelum", f"{stok_awal} buah"),
        ("Stok sesudah", f"{stok_akhir} buah"),
        ("Lama pemrosesan", f"{durasi_proses:.0f} detik"),
    ]
    if HITUNGAN_MANUAL:
        selisih = abs(HITUNGAN_MANUAL - total)
        akurasi = max(0, (1 - selisih / HITUNGAN_MANUAL) * 100)
        baris += [
            ("Hitungan manual", f"{HITUNGAN_MANUAL} buah"),
            ("Selisih", f"{selisih} buah"),
            ("Akurasi", f"{akurasi:.1f} %"),
        ]

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Ringkasan Hasil", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for label, nilai in baris:
        pdf.cell(65, 8, label, border=1)
        pdf.cell(0, 8, nilai, border=1, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    # parameter
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Parameter Pengujian", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 7, f"Confidence: {CONF} | Ukuran input: {IMGSZ} | "
                   f"Lewati frame: {SKIP} | Tracker: BoT-SORT",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    # gambar hasil
    if os.path.exists(FOTO_AKHIR):
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Cuplikan Hasil Deteksi", new_x="LMARGIN", new_y="NEXT")
        pdf.image(FOTO_AKHIR, w=170)
        pdf.ln(4)

    # riwayat stok
    if os.path.exists(CSV_STOK):
        with open(CSV_STOK, newline="") as f:
            rows = list(csv.DictReader(f))[-10:]
        if rows:
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 12)
            pdf.cell(0, 8, "Riwayat Stok Gudang (10 terakhir)",
                     new_x="LMARGIN", new_y="NEXT")
            lebar = [55, 30, 30, 35]
            pdf.set_font("Helvetica", "B", 11)
            for judul, l in zip(["Waktu", "Jenis", "Jumlah", "Stok akhir"], lebar):
                pdf.cell(l, 8, judul, border=1, align="C")
            pdf.ln()
            pdf.set_font("Helvetica", "", 11)
            for r in rows:
                for kolom, l in zip(["waktu", "jenis", "jumlah", "stok_akhir"], lebar):
                    pdf.cell(l, 8, str(r[kolom]), border=1, align="C")
                pdf.ln()

    pdf.output(nama_pdf)
    return nama_pdf


def main():
    mulai = datetime.now()
    model = YOLO(MODEL_PATH)
    cap = cv2.VideoCapture(VIDEO_PATH)
    if not cap.isOpened():
        print("Video gagal dibuka, cek VIDEO_PATH!")
        return

    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frame = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if LEBAR_PROSES and w > LEBAR_PROSES:
        h = int(h * LEBAR_PROSES / w)
        w = LEBAR_PROSES
    posisi_garis = int((h if ARAH == "vertical" else w) * GARIS)

    model.predict(np.zeros((h, w, 3), dtype="uint8"), imgsz=IMGSZ, verbose=False)

    out = cv2.VideoWriter(OUTPUT_VIDEO, cv2.VideoWriter_fourcc(*"mp4v"),
                          max(fps / SKIP, 1), (w, h))

    posisi_lalu, sudah_dihitung = {}, set()
    total, nomor = 0, 0
    pertama = True
    frame_terakhir = None

    while True:
        nomor += 1
        if nomor % SKIP != 0:
            if not cap.grab():
                break
            continue
        ok, frame = cap.read()
        if not ok:
            break

        frame = cv2.resize(frame, (w, h))
        hasil = model.track(frame, persist=True, tracker="botsort.yaml",
                            conf=CONF, imgsz=IMGSZ, verbose=False)[0]

        if hasil.boxes.id is not None:
            kotak = hasil.boxes.xyxy.cpu().numpy()
            ids = hasil.boxes.id.int().cpu().tolist()
            for (x1, y1, x2, y2), tid in zip(kotak, ids):
                cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
                pos = cy if ARAH == "vertical" else cx

                if HITUNG_AWAL and pertama and pos < posisi_garis \
                        and tid not in sudah_dihitung:
                    sudah_dihitung.add(tid)
                    total += 1
                elif tid in posisi_lalu and tid not in sudah_dihitung:
                    if (posisi_lalu[tid] - posisi_garis) * (pos - posisi_garis) < 0:
                        sudah_dihitung.add(tid)
                        total += 1
                posisi_lalu[tid] = pos

                warna = (0, 0, 255) if tid in sudah_dihitung else (0, 255, 0)
                cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), warna, 3)
                cv2.putText(frame, str(tid), (int(x1), int(y1) - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, warna, 2)
            pertama = False

        if ARAH == "vertical":
            cv2.line(frame, (0, posisi_garis), (w, posisi_garis), (255, 0, 0), 4)
        else:
            cv2.line(frame, (posisi_garis, 0), (posisi_garis, h), (255, 0, 0), 4)
        cv2.putText(frame, f"Total Kelapa: {total}", (30, 70),
                    cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 5)
        out.write(frame)
        frame_terakhir = frame

        if (nomor // SKIP) % 30 == 0:
            print(f"...frame {nomor}/{total_frame} | total sementara: {total}")

    cap.release()
    out.release()
    if frame_terakhir is not None:
        cv2.imwrite(FOTO_AKHIR, frame_terakhir)

    print(f"\nTotal kelapa terhitung: {total}")

    # catat stok
    stok_awal = 0
    if os.path.exists(CSV_STOK):
        with open(CSV_STOK, newline="") as f:
            rows = list(csv.DictReader(f))
            if rows:
                stok_awal = int(rows[-1]["stok_akhir"])
    stok_akhir = stok_awal + total if JENIS == "MASUK" else stok_awal - total

    waktu = datetime.now()
    baru = not os.path.exists(CSV_STOK)
    with open(CSV_STOK, "a", newline="") as f:
        wr = csv.writer(f)
        if baru:
            wr.writerow(["waktu", "jenis", "jumlah", "stok_akhir"])
        wr.writerow([waktu.strftime("%Y-%m-%d %H:%M:%S"), JENIS, total, stok_akhir])

    print(f"{JENIS}: {total} kelapa | Stok gudang sekarang: {stok_akhir}")

    # buat laporan PDF
    durasi = (datetime.now() - mulai).total_seconds()
    nama_pdf = buat_pdf(total, JENIS, stok_awal, stok_akhir, waktu, durasi)
    print(f"Video hasil : {OUTPUT_VIDEO}")
    print(f"Laporan PDF : {nama_pdf}")


if __name__ == "__main__":
    main()