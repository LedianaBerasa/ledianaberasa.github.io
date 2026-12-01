
import cv2
import os
import glob
import time
from datetime import datetime
from fpdf import FPDF
from ultralytics import YOLO

# ==========================================
# 1. PENGATURAN
# ==========================================

MODEL_PATH = "runs/detect/train-4/weights/best.pt"
VIDEO_PATH = "deteksi-buah-kelapa-1/video/videoKelapa.mp4"
OUTPUT_PATH = "hasil_hitung_kelapa.mp4"
PDF_PATH = "hasil_deteksi_kelapa.pdf"
FOLDER_BUKTI = "bukti_deteksi"
JUMLAH_BUKTI = 6

IMGSZ = 416
CONF = 0.30

# Posisi garis: 0.60 berarti 60% dari ukuran video
GARIS_POSISI = 0.60

# Jenis garis:
# "horizontal" = garis mendatar, kelapa bergerak naik/turun
# "vertical"   = garis tegak, kelapa bergerak kiri/kanan
SUMBU_GARIS = "horizontal"

# Arah pergerakan kelapa:
# Jika garis horizontal: "turun" atau "naik"
# Jika garis vertical:   "kanan" atau "kiri"
ARAH_GERAK = "turun"

# True: kelapa yang sudah berada di sisi hitungan
# saat video dimulai langsung dihitung.
HITUNG_AWAL = True

# None = deteksi kelas kelapa secara otomatis dari nama kelas model.
# Jika model memiliki beberapa kelas dan nama kelasnya berbeda,
# isi dengan ID kelas yang benar, contoh: [0]
KELAPA_CLASS_IDS = None


def buat_pdf(total, fps, jumlah_frame, lebar, tinggi, durasi_proses, gambar_bukti):
    """Membuat PDF berisi ringkasan dan cuplikan frame hasil deteksi."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=12)

    # Halaman ringkasan
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 12, "HASIL DETEKSI DAN PENGHITUNGAN BUAH KELAPA",
             new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, "Implementasi YOLOv8 dan OpenCV",
             new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(8)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 9, "Ringkasan Hasil", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)

    informasi = [
        ("Tanggal pengujian", datetime.now().strftime("%d-%m-%Y %H:%M:%S")),
        ("Video sumber", os.path.basename(VIDEO_PATH)),
        ("Model", os.path.basename(MODEL_PATH)),
        ("Total kelapa terhitung", f"{total} buah"),
        ("Resolusi video", f"{lebar} x {tinggi}"),
        ("FPS video sumber", f"{fps:.2f} FPS"),
        ("Jumlah frame video", str(jumlah_frame)),
        ("Confidence", str(CONF)),
        ("Ukuran input YOLO", str(IMGSZ)),
        ("Waktu pemrosesan", f"{durasi_proses:.1f} detik"),
    ]

    for label, nilai in informasi:
        pdf.cell(65, 8, label, border=1)
        pdf.cell(0, 8, nilai, border=1, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    pdf.set_font("Helvetica", "I", 9)
    pdf.multi_cell(
        0, 6,
        "Catatan: gambar pada halaman berikut merupakan cuplikan frame "
        "dari video hasil deteksi. Angka total merupakan hasil hitung "
        "program dan perlu dibandingkan dengan jumlah aktual untuk "
        "menilai ketepatannya."
    )

    # Halaman bukti visual: dua gambar per halaman
    if gambar_bukti:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 13)
        pdf.cell(0, 10, "BUKTI VISUAL HASIL DETEKSI",
                 new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

        for indeks, (path_gambar, nomor_frame) in enumerate(gambar_bukti):
            if indeks > 0 and indeks % 2 == 0:
                pdf.add_page()
                pdf.set_font("Helvetica", "B", 13)
                pdf.cell(0, 10, "BUKTI VISUAL HASIL DETEKSI (LANJUTAN)",
                         new_x="LMARGIN", new_y="NEXT")
                pdf.ln(2)

            pdf.set_font("Helvetica", "", 9)
            pdf.cell(0, 7, f"Cuplikan {indeks + 1} - Frame {nomor_frame}",
                     new_x="LMARGIN", new_y="NEXT")
            pdf.image(path_gambar, x=20, w=170)
            pdf.ln(5)

    pdf.output(PDF_PATH)
    return PDF_PATH


# ==========================================
# 2. MEMUAT MODEL
# ==========================================

waktu_mulai = time.time()
print("Memuat model YOLO...")

if not os.path.exists(MODEL_PATH):
    raise SystemExit(f"Model tidak ditemukan: {MODEL_PATH}")

if not os.path.exists(VIDEO_PATH):
    raise SystemExit(f"Video tidak ditemukan: {VIDEO_PATH}")

model = YOLO(MODEL_PATH)

print("Kelas model:", model.names)

# Mencari kelas kelapa berdasarkan nama
if KELAPA_CLASS_IDS is None:
    daftar_kelas = model.names

    if isinstance(daftar_kelas, dict):
        daftar_kelas = daftar_kelas.items()
    else:
        daftar_kelas = enumerate(daftar_kelas)

    KELAPA_CLASS_IDS = [
        int(class_id)
        for class_id, nama in daftar_kelas
        if any(kata in str(nama).lower()
               for kata in ["kelapa", "coconut"])
    ]

    # Jika model hanya memiliki satu kelas, gunakan kelas tersebut
    if not KELAPA_CLASS_IDS and len(model.names) == 1:
        KELAPA_CLASS_IDS = [0]

    if not KELAPA_CLASS_IDS:
        raise SystemExit(
            "Kelas kelapa tidak ditemukan. "
            "Periksa nama kelas model dan isi KELAPA_CLASS_IDS secara manual."
        )

print("ID kelas yang dihitung:", KELAPA_CLASS_IDS)


# ==========================================
# 3. MEMBUKA VIDEO
# ==========================================

cap = cv2.VideoCapture(VIDEO_PATH)

if not cap.isOpened():
    raise SystemExit("Video gagal dibuka!")

lebar = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
tinggi = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

fps = cap.get(cv2.CAP_PROP_FPS)
if fps <= 0:
    fps = 25.0

jumlah_frame = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

# Siapkan folder bukti dan hapus gambar dari proses sebelumnya
os.makedirs(FOLDER_BUKTI, exist_ok=True)
for file_lama in glob.glob(os.path.join(FOLDER_BUKTI, "*.jpg")):
    os.remove(file_lama)

# Tentukan frame yang akan disimpan secara merata dari awal sampai akhir
jumlah_sampel = max(1, JUMLAH_BUKTI)
if jumlah_frame <= 1 or jumlah_sampel == 1:
    frame_bukti = {1}
else:
    frame_bukti = {
        round(i * (jumlah_frame - 1) / (jumlah_sampel - 1)) + 1
        for i in range(jumlah_sampel)
    }
gambar_bukti = []

print(f"Resolusi video: {lebar} x {tinggi}")
print(f"FPS asli video: {fps:.2f}")
print(f"Jumlah frame: {jumlah_frame}")


# ==========================================
# 4. MENYIAPKAN VIDEO HASIL
# ==========================================

fourcc = cv2.VideoWriter_fourcc(*"mp4v")

writer = cv2.VideoWriter(
    OUTPUT_PATH,
    fourcc,
    fps,
    (lebar, tinggi)
)

if not writer.isOpened():
    cap.release()
    raise SystemExit("Gagal membuat file video hasil!")


# ==========================================
# 5. MENENTUKAN GARIS PENGHITUNGAN
# ==========================================

if SUMBU_GARIS == "horizontal":
    posisi_garis = int(tinggi * GARIS_POSISI)
else:
    posisi_garis = int(lebar * GARIS_POSISI)


def berada_di_sisi_hitung(posisi):
    if ARAH_GERAK in ["turun", "kanan"]:
        return posisi >= posisi_garis
    else:
        return posisi <= posisi_garis


def melewati_garis(posisi_lama, posisi_baru):
    if ARAH_GERAK in ["turun", "kanan"]:
        return (
            posisi_lama < posisi_garis
            and posisi_baru >= posisi_garis
        )
    else:
        return (
            posisi_lama > posisi_garis
            and posisi_baru <= posisi_garis
        )


# ==========================================
# 6. VARIABEL PENGHITUNGAN
# ==========================================

total_kelapa = 0

# Menyimpan posisi terakhir setiap ID
posisi_sebelumnya = {}

# Menyimpan ID yang sudah pernah dihitung
# Agar tidak dihitung dua kali
sudah_dihitung = set()

nomor_frame = 0


# ==========================================
# 7. PROSES DETEKSI DAN PENGHITUNGAN
# ==========================================

print("\nMemulai proses penghitungan...")

try:
    while True:

        berhasil, frame = cap.read()

        # Berhenti hanya jika seluruh video sudah selesai
        if not berhasil:
            break

        nomor_frame += 1

        # Deteksi dan tracking setiap frame
        hasil = model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=CONF,
            imgsz=IMGSZ,
            classes=KELAPA_CLASS_IDS,
            verbose=False
        )[0]

        # Mengambil data deteksi
        if hasil.boxes is not None and len(hasil.boxes) > 0:

            kotak = hasil.boxes.xyxy.cpu().numpy()
            kelas = hasil.boxes.cls.int().cpu().tolist()

            if hasil.boxes.id is not None:

                ids = hasil.boxes.id.int().cpu().tolist()

                for box, class_id, track_id in zip(kotak, kelas, ids):

                    x1, y1, x2, y2 = box

                    # Titik tengah objek
                    cx = (x1 + x2) / 2
                    cy = (y1 + y2) / 2

                    if SUMBU_GARIS == "horizontal":
                        posisi = cy
                    else:
                        posisi = cx

                    # ----------------------------------
                    # LOGIKA PENGHITUNGAN
                    # ----------------------------------

                    if track_id not in posisi_sebelumnya:

                        # Hitung langsung jika objek pertama
                        # kali terlihat sudah berada di sisi hitungan
                        if (
                            HITUNG_AWAL
                            and berada_di_sisi_hitung(posisi)
                            and track_id not in sudah_dihitung
                        ):
                            total_kelapa += 1
                            sudah_dihitung.add(track_id)

                    else:

                        posisi_lama = posisi_sebelumnya[track_id]

                        # Hitung ketika objek melewati garis
                        if (
                            melewati_garis(posisi_lama, posisi)
                            and track_id not in sudah_dihitung
                        ):
                            total_kelapa += 1
                            sudah_dihitung.add(track_id)

                    # Simpan posisi terakhir
                    posisi_sebelumnya[track_id] = posisi

                    # ----------------------------------
                    # GAMBAR KOTAK DAN STATUS PENGHITUNGAN
                    # ----------------------------------

                    if track_id in sudah_dihitung:
                        warna = (0, 0, 255)  # Merah = sudah dihitung
                        status = "SUDAH DIHITUNG"
                    else:
                        warna = (0, 255, 0)  # Hijau = belum dihitung
                        status = "BELUM DIHITUNG"

                    # Gambar kotak di sekitar kelapa
                    titik_kiri_atas = (int(x1), int(y1))
                    titik_kanan_bawah = (int(x2), int(y2))

                    cv2.rectangle(
                        frame,
                        titik_kiri_atas,
                        titik_kanan_bawah,
                        warna,
                        2
                    )

                    # Tampilkan ID dan status agar mudah dibedakan
                    teks_status = f"ID:{track_id} - {status}"
                    ukuran_teks, baseline = cv2.getTextSize(
                        teks_status,
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        2
                    )
                    lebar_teks, tinggi_teks = ukuran_teks

                    # Letakkan label di atas kotak; jika terlalu dekat
                    # dengan tepi atas video, letakkan di dalam kotak.
                    label_y = int(y1) - 8
                    if label_y - tinggi_teks - baseline < 0:
                        label_y = int(y1) + tinggi_teks + 10

                    label_x = max(0, int(x1))
                    label_kiri = label_x
                    label_atas = max(0, label_y - tinggi_teks - baseline)
                    label_kanan = min(lebar, label_x + lebar_teks + 8)
                    label_bawah = min(tinggi, label_y + baseline)

                    # Latar label menggunakan warna yang sama dengan kotak
                    cv2.rectangle(
                        frame,
                        (label_kiri, label_atas),
                        (label_kanan, label_bawah),
                        warna,
                        -1
                    )

                    cv2.putText(
                        frame,
                        teks_status,
                        (label_x + 4, label_y),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA
                    )

        # ----------------------------------
        # GAMBAR GARIS PENGHITUNGAN
        # ----------------------------------

        if SUMBU_GARIS == "horizontal":

            cv2.line(
                frame,
                (0, posisi_garis),
                (lebar, posisi_garis),
                (255, 0, 0),
                3
            )

        else:

            cv2.line(
                frame,
                (posisi_garis, 0),
                (posisi_garis, tinggi),
                (255, 0, 0),
                3
            )

        # ----------------------------------
        # MENAMPILKAN TOTAL KELAPA
        # ----------------------------------

        cv2.rectangle(
            frame,
            (15, 15),
            (390, 85),
            (0, 0, 0),
            -1
        )

        cv2.putText(
            frame,
            f"Total Kelapa: {total_kelapa}",
            (30, 62),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            (255, 255, 255),
            3
        )

        # Simpan setiap frame agar durasi video tetap utuh
        writer.write(frame)

        # Simpan beberapa frame yang sudah diberi kotak, ID, garis, dan total
        if nomor_frame in frame_bukti:
            nama_gambar = os.path.join(
                FOLDER_BUKTI, f"bukti_frame_{nomor_frame:06d}.jpg"
            )
            if cv2.imwrite(nama_gambar, frame):
                gambar_bukti.append((nama_gambar, nomor_frame))

        # Informasi progres di terminal
        if nomor_frame % 100 == 0:
            persen = (
                nomor_frame / jumlah_frame * 100
                if jumlah_frame > 0 else 0
            )

            print(
                f"Proses: {nomor_frame}/{jumlah_frame} "
                f"frame ({persen:.1f}%) | "
                f"Total kelapa: {total_kelapa}"
            )

finally:
    cap.release()
    writer.release()

print("\nProses penghitungan selesai!")
print("Total kelapa:", total_kelapa)
print("Video hasil disimpan di:", OUTPUT_PATH)

# Buat PDF otomatis setelah seluruh video selesai diproses
durasi_proses = time.time() - waktu_mulai
nama_pdf = buat_pdf(
    total_kelapa, fps, jumlah_frame, lebar, tinggi,
    durasi_proses, gambar_bukti
)
print("PDF hasil deteksi disimpan di:", nama_pdf)


# ==========================================
# 8. MEMUTAR VIDEO HASIL DENGAN FPS ASLI
# ==========================================

print("\nMemutar video hasil penghitungan...")

video_hasil = cv2.VideoCapture(OUTPUT_PATH)

if not video_hasil.isOpened():
    raise SystemExit("Video hasil gagal dibuka!")

cv2.namedWindow("Hasil Penghitungan Kelapa", cv2.WINDOW_NORMAL)
cv2.resizeWindow("Hasil Penghitungan Kelapa", 1100, 650)

jeda = max(1, int(1000 / fps))

while True:

    berhasil, frame = video_hasil.read()

    if not berhasil:
        break

    cv2.imshow("Hasil Penghitungan Kelapa", frame)

    tombol = cv2.waitKey(jeda) & 0xFF

    # Tekan Q untuk keluar
    if tombol == ord("q"):
        break

    # Tekan P untuk jeda
    if tombol == ord("p"):
        while True:
            tombol_jeda = cv2.waitKey(0) & 0xFF

            if tombol_jeda == ord("p"):
                break

            if tombol_jeda == ord("q"):
                video_hasil.release()
                cv2.destroyAllWindows()
                raise SystemExit("Pemutaran dihentikan pengguna.")

video_hasil.release()
cv2.destroyAllWindows()

print("Pemutaran video selesai.")
print("Total akhir kelapa:", total_kelapa)
