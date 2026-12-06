from django.db import migrations

# Historical snapshot of GeoNLP prefectural-office representative points (CC BY 4.0).
PREFECTURE_SAMPLE_CENTERS = {
    1: "43.06401,141.34693",
    2: "40.82443,140.74018",
    3: "39.70362,141.15230",
    4: "38.26850,140.87178",
    5: "39.71813,140.10260",
    6: "38.24030,140.36293",
    7: "37.75015,140.46750",
    8: "36.34068,140.44408",
    9: "36.56613,139.88351",
    10: "36.39088,139.06073",
    11: "35.85736,139.64900",
    12: "35.60428,140.12313",
    13: "35.68963,139.69178",
    14: "35.44770,139.64259",
    15: "37.90246,139.02334",
    16: "36.69580,137.21081",
    17: "36.59482,136.62535",
    18: "36.06562,136.22128",
    19: "35.66488,138.56906",
    20: "36.65128,138.18094",
    21: "35.39169,136.72271",
    22: "34.97700,138.38132",
    23: "35.18083,136.90658",
    24: "34.73057,136.50889",
    25: "35.00418,135.86860",
    26: "35.02141,135.75563",
    27: "34.68692,135.51931",
    28: "34.69118,135.18325",
    29: "34.68506,135.83282",
    30: "34.22608,135.16767",
    31: "35.50343,134.23840",
    32: "35.47660,133.04866",
    33: "34.66159,133.93487",
    34: "34.39634,132.45937",
    35: "34.18597,131.47150",
    36: "34.06578,134.55961",
    37: "34.34044,134.04330",
    38: "33.84174,132.76611",
    39: "33.56137,133.52954",
    40: "33.60620,130.41802",
    41: "33.24944,130.29920",
    42: "32.74982,129.86860",
    43: "32.78938,130.74200",
    44: "33.23823,131.61243",
    45: "31.91084,131.42372",
    46: "31.56007,130.55820",
    47: "26.21278,127.67946",
}


def update_prefecture_representative_land_locations(apps, schema_editor):
    land_model = apps.get_model("soil_analysis", "Land")
    database = schema_editor.connection.alias

    for prefecture_code, center in PREFECTURE_SAMPLE_CENTERS.items():
        first_land_id = 1001 + (prefecture_code - 1) * 3
        prefecture_code_marker = f"prefecture_code={prefecture_code:02d}"
        lands = list(
            land_model.objects.using(database).filter(
                pk__range=(first_land_id, first_land_id + 2),
                remark__contains=prefecture_code_marker,
            )
        )

        for land in lands:
            land.center = center
            if not land.name.startswith("【サンプル】"):
                land.name = f"【サンプル】{land.name}"
            if "sample=true" not in (land.remark or ""):
                land.remark = (
                    f"{land.remark}; sample=true; "
                    "coordinate_source=prefectural_office"
                )

        if lands:
            land_model.objects.using(database).bulk_update(
                lands, ["center", "name", "remark"]
            )


class Migration(migrations.Migration):
    dependencies = [("soil_analysis", "0029_land_review_comment_sources")]

    operations = [
        migrations.RunPython(
            update_prefecture_representative_land_locations,
            migrations.RunPython.noop,
        ),
    ]
