"""
migrate_dataset.py - Migrasi AMAN dataset lama (V1) ke struktur V2.

  python migrate_dataset.py              -> migrasi folder lama dataset/wajah/<nama>/*.jpg
  python migrate_dataset.py --map map.json  -> ID diambil dari file, mis. {"Budi": "2023001"}
  python migrate_dataset.py --rebuild    -> hanya hitung ulang embeddings_v2.pkl dari foto yang ada

Yang dilakukan (urut):
  1. BACKUP seluruh dataset/ dan models/embeddings.pkl ke backup_<tanggal>/ (tidak pernah ditimpa).
  2. Tiap folder lama dataset/wajah/<nama>/ berisi foto langsung -> foto DISALIN ke
     dataset/wajah/<id_anggota>/front/ (ID ditanyakan), lalu folder lama DIPINDAHKAN ke dataset/_legacy/.
  3. Embedding dibuat ulang ke models/embeddings_v2.pkl. File embeddings.pkl lama tidak disentuh.
Tidak ada file yang dihapus. Foto lama hanya frontal; untuk pengenalan multi-sudut, daftarkan ulang
lewat dashboard (hapus anggota lama dahulu agar ID bisa dipakai lagi).
"""
import argparse
import json
import shutil
import sys
import time

from face_engine import (BASE, DATASET, EMBEDDINGS_FILE_LEGACY, IMAGE_EXT, LEGACY_DIR, FaceAnalyzer,
                         FaceEmbedder, rebuild_database, safe_id, write_meta)


def legacy_folders():
    found = []
    if DATASET.exists():
        for d in sorted(p for p in DATASET.iterdir() if p.is_dir()):
            has_photo = any(f.suffix.lower() in IMAGE_EXT for f in d.iterdir() if f.is_file())
            has_pose_dirs = any(p.is_dir() for p in d.iterdir())
            if has_photo and not has_pose_dirs:
                found.append(d)
    return found


def make_backup():
    target = BASE / f"backup_{time.strftime('%Y%m%d_%H%M%S')}"
    if target.exists():
        sys.exit(f"Backup {target.name} sudah ada, hentikan agar tidak menimpa.")
    target.mkdir()
    if (BASE / "dataset").exists():
        shutil.copytree(BASE / "dataset", target / "dataset")
    if EMBEDDINGS_FILE_LEGACY.exists():
        (target / "models").mkdir()
        shutil.copy2(EMBEDDINGS_FILE_LEGACY, target / "models" / "embeddings.pkl")
    print(f"Backup dibuat: {target}")
    return target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="hanya hitung ulang embedding")
    ap.add_argument("--map", help="file JSON pemetaan nama folder lama -> ID anggota")
    args = ap.parse_args()

    legacy = [] if args.rebuild else legacy_folders()
    mapping = {}
    if args.map:
        with open(args.map, "r", encoding="utf-8") as f:
            mapping = json.load(f)

    if not args.rebuild and not legacy:
        print("Tidak ada dataset lama (folder berisi foto langsung) yang perlu dimigrasi.")
        print("Jika hanya ingin menghitung ulang embedding: python migrate_dataset.py --rebuild")
        return

    make_backup()
    used = set(p.name for p in DATASET.iterdir() if p.is_dir()) if DATASET.exists() else set()
    for old in legacy:
        default = safe_id(old.name)
        new_id = safe_id(mapping.get(old.name, "")) if mapping else ""
        while not new_id:
            ans = input(f"ID anggota untuk folder lama '{old.name}' [{default}]: ").strip() or default
            new_id = safe_id(ans)
            if new_id in used and new_id != old.name:
                print("  ID itu sudah dipakai, pilih yang lain.")
                new_id = ""
        if new_id in used and new_id != old.name:
            sys.exit(f"ID {new_id} sudah dipakai. Hentikan; tidak ada perubahan lebih lanjut.")
        # Salin ke struktur baru. Jika ID sama dengan nama folder lama, pindahkan dulu ke _legacy.
        LEGACY_DIR.mkdir(parents=True, exist_ok=True)
        legacy_target = LEGACY_DIR / f"{old.name}_{time.strftime('%Y%m%d_%H%M%S')}"
        shutil.move(str(old), str(legacy_target))
        front = DATASET / new_id / "front"
        front.mkdir(parents=True, exist_ok=True)
        count = 0
        for photo in sorted(legacy_target.iterdir()):
            if photo.is_file() and photo.suffix.lower() in IMAGE_EXT:
                shutil.copy2(photo, front / photo.name)
                count += 1
        write_meta(DATASET / new_id, {"id_anggota": new_id, "nama": old.name, "dimigrasi_dari": old.name,
                                      "jumlah_sampel": count, "pose": {"front": count}})
        used.add(new_id)
        print(f"  {old.name} -> {new_id} ({count} foto ke front/). Folder lama dipindahkan ke {legacy_target}")

    print("Memuat model dan menghitung embedding (beberapa menit untuk banyak foto)...")
    embedder = FaceEmbedder()
    embedder.load()
    analyzer = FaceAnalyzer()
    db = rebuild_database(embedder, analyzer)
    print(f"Selesai. {db.count()} anggota tersimpan di models/embeddings_v2.pkl")


if __name__ == "__main__":
    main()
