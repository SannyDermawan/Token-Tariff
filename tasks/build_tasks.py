"""Task pairs and their answer keys. Run `python -m tasks.build_tasks` to rewrite tasks.jsonl.

Each pair says the same thing in English and in Indonesian, each in the number and date
style its speakers use. Keys are computed by the tools from canonical values (plain
integers and ISO dates), never by a model.

Fairness rule: both sides of a pair use the same form. If one writes a date in digits, so does
the other, each in its own order (02/15/2027 and 15/02/2027). Every date in digits has a day
above 12, so it has one reading only. The same goes for amounts: digits against digits,
"300k" against "300rb", words against words.
"""
from __future__ import annotations

import json
from pathlib import Path

from agent.tools import calc_fee, find_slot, get_requirements

OUT = Path(__file__).parent / "tasks.jsonl"
FRESH_OUT = Path(__file__).parent / "fresh.jsonl"

# id, category, English turns, Indonesian turns, canonical steps
T = [
    ("d01", "documents", ["What documents do I need to renew my passport?"],
     ["Dokumen apa aja yang perlu disiapin buat perpanjang paspor?"],
     [("req", "passport_renewal")]),
    ("d02", "documents", ["I lost my passport. What do I need to bring to get a replacement?"],
     ["Paspor saya hilang. Apa saja yang harus dibawa untuk bikin penggantinya?"],
     [("req", "passport_lost")]),
    ("d03", "documents", ["My baby was just born. What are the requirements for a birth certificate?"],
     ["Anak saya baru lahir. Syarat bikin akta kelahiran apa saja ya?"],
     [("req", "birth_certificate")]),
    ("d04", "documents", ["My ID card is gone. What documents do I need for a new one?"],
     ["KTP saya hilang, mau bikin lagi. Butuh dokumen apa saja?"],
     [("req", "id_card_lost")]),
    ("d05", "documents", ["I want to open a small food stall. What do I need for the business permit?"],
     ["Saya mau buka usaha makanan kecil-kecilan. Syarat izin usahanya apa saja?"],
     [("req", "business_permit")]),
    ("d06", "documents", ["We just got married and want to update our family card. Which documents are needed?"],
     ["Kami baru menikah dan mau mengubah Kartu Keluarga. Dokumen apa yang diperlukan?"],
     [("req", "family_card_update")]),
    ("d07", "documents", ["How do I sign up for health insurance? Which documents should I prepare?"],
     ["Cara daftar BPJS Kesehatan gimana? Dokumen apa yang harus saya siapkan?"],
     [("req", "health_insurance_registration")]),
    ("d08", "documents", ["My driving license expires next month and I want to extend it. What should I bring?"],
     ["SIM saya habis masa berlakunya bulan depan dan mau diperpanjang. Harus bawa apa saja?"],
     [("req", "driving_license_renewal")]),

    ("f01", "fees", ["How much is a passport renewal? I have Rp500,000. How much change will I get?"],
     ["Biaya perpanjang paspor berapa? Saya bawa uang Rp500.000. Kembaliannya berapa?"],
     [("fee", "passport_renewal", {"cash": 500000})]),
    ("f02", "fees", ["I need a new driving license, express service. I have 300k. What's the total, and how much is left?"],
     ["Saya mau bikin SIM baru, layanan kilat. Uang saya 300rb. Totalnya berapa dan sisanya berapa?"],
     [("fee", "driving_license_new", {"express": True, "cash": 300000})]),
    ("f03", "fees", ["I lost my passport and only have three hundred fifty thousand rupiah. What's the fee, and how much am I short?"],
     ["Paspor saya hilang dan uang saya cuma tiga ratus lima puluh ribu rupiah. Biayanya berapa dan kurangnya berapa?"],
     [("fee", "passport_lost", {"cash": 350000})]),
    ("f04", "fees", ["What's the annual tax for a motorcycle valued at Rp18,500,000?"],
     ["Pajak tahunan untuk motor yang nilainya Rp18.500.000 berapa ya?"],
     [("fee", "vehicle_tax", {"declared_value": 18500000})]),
    ("f05", "fees", ["How much is a small business permit if my capital is 75 million?"],
     ["Biaya izin usaha mikro berapa kalau modal saya 75 juta?"],
     [("fee", "business_permit", {"declared_value": 75000000})]),
    ("f06", "fees", ["My salary is 4.5 million a month. How much do I pay for health insurance registration?"],
     ["Gaji saya 4,5 juta sebulan. Berapa yang harus saya bayar untuk daftar BPJS Kesehatan?"],
     [("fee", "health_insurance_registration", {"declared_value": 4500000})]),
    ("f07", "fees", ["I need 3 copies of the police clearance certificate. I'm bringing Rp150,000. What's the total and my change?"],
     ["Saya butuh SKCK 3 rangkap. Saya bawa Rp150.000. Totalnya berapa dan kembaliannya berapa?"],
     [("fee", "police_record", {"copies": 3, "cash": 150000})]),
    ("f08", "fees", ["My car is valued at Rp122,750,000 and I have 2 million in cash. What's the yearly tax, and how much money is left?"],
     ["Nilai mobil saya Rp122.750.000 dan saya punya uang tunai 2 juta. Pajak setahunnya berapa, dan uangnya masih sisa berapa?"],
     [("fee", "vehicle_tax", {"declared_value": 122750000, "cash": 2000000})]),
    ("f09", "fees", ["2 copies of a birth certificate, express please. I have two hundred thousand rupiah. Total and change?"],
     ["Akta kelahiran 2 rangkap, yang kilat ya. Uang saya dua ratus ribu rupiah. Total dan kembaliannya berapa?"],
     [("fee", "birth_certificate", {"copies": 2, "express": True, "cash": 200000})]),
    ("f10", "fees", ["Express small business permit with a capital of Rp120,000,000. If I pay with half a million, how much do I get back?"],
     ["Izin usaha mikro pakai layanan kilat, modal saya Rp120.000.000. Kalau saya bayar pakai uang setengah juta, kembaliannya berapa?"],
     [("fee", "business_permit", {"declared_value": 120000000, "express": True, "cash": 500000})]),

    ("s01", "schedule", ["What's the earliest slot at the Sagara office on 01/14/2027?"],
     ["Slot paling pagi di kantor Sagara tanggal 14/01/2027 jam berapa?"],
     [("slot", "sagara", "2027-01-14", None)]),
    ("s02", "schedule", ["Is there a slot at the Arunika office next Monday at 2 PM or later?"],
     ["Senin depan di kantor Arunika ada slot jam 2 siang ke atas?"],
     [("slot", "arunika", "2027-01-11", "14:00")]),
    ("s03", "schedule", ["I want to visit the Tirtamaya office the day after tomorrow. What's the first open slot?"],
     ["Lusa saya mau ke kantor Tirtamaya. Slot pertama yang kosong jam berapa?"],
     [("slot", "tirtamaya", "2027-01-07", None)]),
    ("s04", "schedule", ["Walanta office, Saturday, January 9, 2027, after 9:30 AM. What's the first slot?"],
     ["Kantor Walanta, Sabtu 9 Januari 2027, setelah jam 09.30. Slot pertamanya jam berapa?"],
     [("slot", "walanta", "2027-01-09", "09:30")]),
    ("s05", "schedule", ["Can I come to the Sagara office on 02/15/2027 at 1 PM? If not, what's the next slot that day?"],
     ["Bisa nggak saya datang ke kantor Sagara tanggal 15/02/2027 jam 1 siang? Kalau nggak bisa, slot berikutnya hari itu jam berapa?"],
     [("slot", "sagara", "2027-02-15", "13:00")]),
    ("s06", "schedule", ["Arunika office, Wednesday January 13, half past one in the afternoon. What's the first slot from then?"],
     ["Kantor Arunika, Rabu 13 Januari, mulai jam setengah dua siang. Slot pertama yang kosong jam berapa?"],
     [("slot", "arunika", "2027-01-13", "13:30")]),
    ("s07", "schedule", ["Find me a slot at the Tirtamaya office on March 5, 2027, from 10:30 AM."],
     ["Tolong carikan slot di kantor Tirtamaya tanggal 5 Maret 2027, mulai jam 10.30."],
     [("slot", "tirtamaya", "2027-03-05", "10:30")]),

    ("m01", "multi_turn", ["What do I need to renew my passport?",
                           "I want the express service and I have Rp1,000,000. What's the total and the change?",
                           "Get me the first slot at the Sagara office on February 12, 2027 from 9 AM, then sum everything up."],
     ["Syarat perpanjang paspor apa saja?",
      "Saya mau yang kilat dan bawa uang Rp1.000.000. Totalnya berapa dan kembaliannya berapa?",
      "Carikan slot pertama di kantor Sagara tanggal 12 Februari 2027 mulai jam 9 pagi, terus rangkum semuanya."],
     [("req", "passport_renewal"), ("fee", "passport_renewal", {"express": True, "cash": 1000000}),
      ("slot", "sagara", "2027-02-12", "09:00")]),
    ("m02", "multi_turn", ["How much is a new driving license?",
                           "What if I take the express service?",
                           "I have 250k. Is that enough, and how much is left?",
                           "Good. Which documents should I bring? Sum everything up too."],
     ["Biaya bikin SIM baru berapa?",
      "Kalau pakai layanan kilat jadi berapa?",
      "Uang saya 250rb. Cukup nggak, dan sisanya berapa?",
      "Oke. Dokumen yang harus dibawa apa saja? Sekalian rangkum semuanya."],
     [("fee", "driving_license_new", {"express": True, "cash": 250000}), ("req", "driving_license_new")]),
    ("m03", "multi_turn", ["What documents do I need to pay my annual vehicle tax?",
                           "My motorcycle is valued at Rp31,200,000. How much is the tax?",
                           "I only have half a million. How much am I short? Sum everything up."],
     ["Dokumen apa saja yang diperlukan untuk bayar pajak kendaraan tahunan?",
      "Nilai motor saya Rp31.200.000. Pajaknya berapa?",
      "Uang saya cuma setengah juta. Kurangnya berapa? Rangkum semuanya."],
     [("req", "vehicle_tax"), ("fee", "vehicle_tax", {"declared_value": 31200000, "cash": 500000})]),
    ("m04", "multi_turn", ["How much is a small business permit with a capital of 50 million?",
                           "And with the express service?",
                           "Okay, express. Find the first slot at the Walanta office on January 20, 2027 after 1 PM, then give me the total and the schedule."],
     ["Biaya izin usaha mikro dengan modal 50 juta berapa?",
      "Kalau yang kilat berapa?",
      "Oke, yang kilat saja. Carikan slot pertama di kantor Walanta tanggal 20 Januari 2027 setelah jam 1 siang, lalu kasih total biaya dan jadwalnya."],
     [("fee", "business_permit", {"declared_value": 50000000, "express": True}),
      ("slot", "walanta", "2027-01-20", "13:00")]),
    ("m05", "multi_turn", ["I lost my ID card. What do I need to bring?",
                           "Express service, and I have 100k. What's the total and the change?",
                           "For the schedule, what's the first slot at the Tirtamaya office next Monday from 9 AM? Sum everything up."],
     ["KTP saya hilang. Harus bawa apa saja?",
      "Pakai layanan kilat, uang saya 100rb. Total dan kembaliannya berapa?",
      "Buat jadwalnya, carikan slot pertama di kantor Tirtamaya Senin depan, mulai jam 9 pagi. Rangkum semuanya."],
     [("req", "id_card_lost"), ("fee", "id_card_lost", {"express": True, "cash": 100000}),
      ("slot", "tirtamaya", "2027-01-11", "09:00")]),
]


# Twelve new pairs for the slip check (agent/slip.py). They were written after the check and were not used
# to shape it, and the agent had never been asked them.
FRESH = [
    ("x01", "fees", ["4 copies of my marriage certificate, please. I have 100k. What's the total and the change?"],
     ["Kutipan akta nikah 4 rangkap ya. Uang saya 100rb. Totalnya berapa dan kembaliannya berapa?"],
     [("fee", "marriage_certificate_copy", {"copies": 4, "cash": 100000})]),
    ("x02", "fees", ["I'm in a hurry. 2 copies of the police clearance certificate, the fast way. How much is that in total?"],
     ["Saya buru-buru. SKCK 2 rangkap, yang cepat. Totalnya jadi berapa?"],
     [("fee", "police_record", {"copies": 2, "express": True})]),
    ("x03", "fees", ["Can I get 5 copies of my son's birth certificate? I'm bringing Rp200,000. How much is left?"],
     ["Bisa minta akta kelahiran anak saya 5 rangkap? Saya bawa Rp200.000. Sisanya berapa?"],
     [("fee", "birth_certificate", {"copies": 5, "cash": 200000})]),
    ("x04", "fees", ["First passport for me, and it has to be the express service. I have 2 million. Total and change?"],
     ["Saya mau bikin paspor pertama, harus yang kilat. Uang saya 2 juta. Total dan kembaliannya berapa?"],
     [("fee", "passport_new", {"express": True, "cash": 2000000})]),
    ("x05", "fees", ["Renewing my driving license, and I'd like it done quickly. I have Rp200,000. How much do I get back?"],
     ["Perpanjang SIM, maunya cepat jadi. Uang saya Rp200.000. Kembaliannya berapa?"],
     [("fee", "driving_license_renewal", {"express": True, "cash": 200000})]),
    ("x06", "fees", ["Express update of our family card, and I need 2 copies. What's the total?"],
     ["Perubahan Kartu Keluarga yang kilat, dan saya butuh 2 rangkap. Totalnya berapa?"],
     [("fee", "family_card_update", {"copies": 2, "express": True})]),
    ("x07", "schedule", ["Is anything open at the Walanta office tomorrow from 11 AM?"],
     ["Besok di kantor Walanta ada slot mulai jam 11 siang?"],
     [("slot", "walanta", "2027-01-06", "11:00")]),
    ("x08", "schedule", ["I can come to the Sagara office next Thursday from 10 AM. Which slot is first?"],
     ["Saya bisa datang ke kantor Sagara Kamis depan mulai jam 10 pagi. Slot pertamanya jam berapa?"],
     [("slot", "sagara", "2027-01-14", "10:00")]),
    ("x09", "schedule", ["The day after tomorrow, Arunika office, from 9 AM. What's the first free slot?"],
     ["Lusa, kantor Arunika, mulai jam 9 pagi. Slot kosong pertamanya jam berapa?"],
     [("slot", "arunika", "2027-01-07", "09:00")]),
    ("x10", "documents", ["My passport is lost and I need the replacement fast. What do I bring, and what's the total?"],
     ["Paspor saya hilang dan saya butuh penggantinya cepat. Harus bawa apa saja, dan totalnya berapa?"],
     [("req", "passport_lost"), ("fee", "passport_lost", {"express": True})]),
    ("x11", "documents", ["I need 3 copies of my marriage certificate. Which documents do you want, and how much is it?"],
     ["Saya perlu kutipan akta nikah 3 rangkap. Dokumennya apa saja, dan totalnya berapa?"],
     [("req", "marriage_certificate_copy"), ("fee", "marriage_certificate_copy", {"copies": 3})]),
    ("x12", "documents", ["I'm getting my first driving license. What do I bring, and what does it cost with the quick service?"],
     ["Saya mau bikin SIM pertama. Harus bawa apa saja, dan berapa biayanya kalau pakai layanan cepat?"],
     [("req", "driving_license_new"), ("fee", "driving_license_new", {"express": True})]),
]


def build(tasks=T) -> list[dict]:
    rows = []
    for tid, cat, en, idn, steps in tasks:
        key: dict = {}
        canon: dict = {}
        for s in steps:
            if s[0] == "req":
                key["documents"] = sorted(get_requirements(s[1])[0]["documents"])
            elif s[0] == "fee":
                out, _ = calc_fee(s[1], s[2])
                key["total_idr"] = out["total_idr"]
                if "change_idr" in out:
                    key["change_idr"] = out["change_idr"]
                canon |= {k: v for k, v in s[2].items() if k in ("cash", "declared_value")}
            else:
                out, _ = find_slot(s[1], s[2], s[3])
                assert out["first_slot"], (tid, out)
                key |= {"date": s[2], "time": out["first_slot"]}
                canon["date"] = s[2]
                if s[3]:
                    canon["time"] = s[3]
        assert len(en) == len(idn)
        rows.append({"id": tid, "category": cat, "en": en, "id_text": idn, "key": key, "canonical": canon})
    return rows


def load(path: Path = OUT) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


if __name__ == "__main__":
    for path, tasks in ((OUT, T), (FRESH_OUT, FRESH)):
        rows = build(tasks)
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        print(f"{len(rows)} task pairs -> {path}")
