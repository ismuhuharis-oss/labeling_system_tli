import os
import pandas as pd


def build_template_excel():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    static_dir = os.path.join(base_dir, "static")
    os.makedirs(static_dir, exist_ok=True)

    data_contoh = [
        {
            "header_title": "VIETNAM ZHONGJU",
            "po_number": "0070029191/TR01000AP1",
            "material_name": "Canvas 6N(50*30) 47\" Greige\n100% COTTON (Woven Fabric)",
            "color": "Natural",
            "c_no": "7/30",
            "meter": 91.44,
            "yard": "",
            "qty": "",
            "gw": "25,6 Kg",
            "nw": "25,4 Kg",
        },
        {
            "header_title": "VIETNAM ZHONGJU",
            "po_number": "0070029192/TR01000AP2",
            "material_name": "Twill 2/1 20x16 58\" Dyed\n65% Polyester 35% Cotton",
            "color": "Navy Blue",
            "c_no": "8/30",
            "meter": "",
            "yard": 100,
            "qty": "",
            "gw": "28,0 Kg",
            "nw": "27,7 Kg",
        },
        {
            "header_title": "KOREA TEXTILE CO.",
            "po_number": "0070029193/TR01000AP3",
            "material_name": "Poplin 40s 60\" Combed",
            "color": "Off White",
            "c_no": "9/30",
            "meter": 50,
            "yard": 54.68,
            "qty": "54.68 YRD (50 MTR)",
            "gw": "15,2 Kg",
            "nw": "14,9 Kg",
        },
    ]

    petunjuk_rows = [
        {"Kolom": "header_title", "Keterangan": "Judul header kanan di label PDF (contoh: VIETNAM ZHONGJU)"},
        {"Kolom": "po_number", "Keterangan": "Nomor PO (contoh: 0070029191/TR01000AP1)"},
        {"Kolom": "material_name", "Keterangan": "Nama material; bisa lebih dari 1 baris"},
        {"Kolom": "color", "Keterangan": "Warna bahan (contoh: Natural)"},
        {"Kolom": "c_no", "Keterangan": "Nomor karton/roll/lot (contoh: 7/30)"},
        {"Kolom": "meter", "Keterangan": "Panjang dalam Meter (otomatis dikonversi ke Yard jika yard kosong)"},
        {"Kolom": "yard", "Keterangan": "Panjang dalam Yard (otomatis dikonversi ke Meter jika meter kosong)"},
        {"Kolom": "qty", "Keterangan": "Isi manual bila tidak menggunakan konversi meter/yard"},
        {"Kolom": "gw", "Keterangan": "Gross Weight (contoh: 25,6 Kg)"},
        {"Kolom": "nw", "Keterangan": "Net Weight (contoh: 25,4 Kg)"},
    ]

    df_data = pd.DataFrame(data_contoh)
    df_guide = pd.DataFrame(petunjuk_rows)

    targets = [
        os.path.join(base_dir, "template_import_lengkap.xlsx"),
        os.path.join(static_dir, "template_import_lengkap.xlsx"),
        os.path.join(base_dir, "template_import.xlsx"),
        os.path.join(static_dir, "template_import.xlsx"),
    ]

    col_widths_data = {
        "A": 22,
        "B": 26,
        "C": 40,
        "D": 16,
        "E": 14,
        "F": 12,
        "G": 12,
        "H": 24,
        "I": 14,
        "J": 14,
    }

    for path in targets:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df_data.to_excel(writer, sheet_name="Data_Label", index=False)
            df_guide.to_excel(writer, sheet_name="Petunjuk_Format", index=False)

            ws_data = writer.sheets["Data_Label"]
            for col_letter, width in col_widths_data.items():
                ws_data.column_dimensions[col_letter].width = width

            ws_guide = writer.sheets["Petunjuk_Format"]
            ws_guide.column_dimensions["A"].width = 18
            ws_guide.column_dimensions["B"].width = 62

        print(f"Berhasil membuat: {path}")


if __name__ == "__main__":
    build_template_excel()