"""Generate distinct CBEFF sample files for the ABIS testing kit.

The upstream sample_data shipped only 3 CBEFF files whose biometric content
(BDB) was identical across all of them, while persona_data.json declares 14
personas. Tests #5, #7 and others assume personas are biometrically distinct
except where the name says _duplicate_, so a correct ABIS returned extra
candidates and the tests failed.

This script builds a complete sample set:
  - 8 distinct base biometrics (one per checksum group)
  - duplicate personas reuse their group's biometric
  - reference ids are stable, readable ids (person1..person11 style)

Usage:
    python generate_sample_data.py --source <dir-with-iris-pngs> --dest <sample_data>

The source directory must contain at least 8 distinct iris PNG files.
"""
import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
import uuid

try:
    from PIL import Image
except ImportError:
    print("Pillow is required: pip install Pillow", file=sys.stderr)
    sys.exit(1)

# persona -> group mapping. Personas in the same group share biometrics
# (duplicates). Groups must be biometrically distinct from each other.
PERSONA_GROUPS = {
    'person1': 'g8',              # upstream defect: person1 shared person7's biometrics
    'person7': 'g1',
    'person7_duplicate_1': 'g1',
    'person7_duplicate_2': 'g1',
    'person5': 'g2',
    'person5_duplicate_1': 'g2',
    'person10': 'g3',             # upstream defect: person10 shared person5's biometrics
    'person6': 'g4',
    'person6_duplicate_1': 'g4',
    'person6_duplicate_2': 'g4',
    'person11': 'g5',             # upstream defect: person11 shared person6's biometrics
    'person4': 'g6',
    'person9': 'g7',              # upstream defect: person9 shared person4's biometrics
}

# personas that must NOT have a cbeff file
NO_CBEFF = {
    'person2_unknown': 'no_cbeff_egegej3k53u9mf93859v390v3',
    'person3_no_reference_id': '',
    'person8_no_reference_id': '',
    'person12_without_cbeff': 'any_reference_id_that_is_not_inserted',
}


def stable_uuid(persona):
    """A deterministic RFC-4122 v4-form UUID for a persona name.

    Many ABIS implementations (vse among them) key people by the 16 bytes of
    a 36-character UUID reference id and refuse anything else, so the sample
    set uses UUID reference ids. Deriving them from the persona name keeps the
    set reproducible: the same name always maps to the same UUID.
    """
    h = hashlib.md5(('abis-testing-kit:' + persona).encode()).digest()
    b = bytearray(h[:16])
    b[6] = (b[6] & 0x0F) | 0x40  # version 4
    b[8] = (b[8] & 0x3F) | 0x80  # RFC 4122 variant
    return str(uuid.UUID(bytes=bytes(b)))

# The CBEFF format below mirrors what a real MOSIP datashare/BDR serves:
# lowercase elements with attributes (xmltodict reads @type/@subtype), the
# urn:oid namespace, and a plain JPEG BDB. The upstream sample_data used
# uppercase element-style XML (<BDBInfo><Type>IRIS</Type>...) which a real
# MOSIP embedding extractor rejects with 422-PKT-ERR (missing field `bir`).
#
# Each file carries BOTH eyes of one subject (SD301D captures L and R per
# person), like real MOSIP iris CBEFFs do. A single-eye file makes the
# extractor answer 422-PKT-ERR-IRIS-BIOEXC-<side>, which some ABIS
# implementations treat as a hard failure.
TEMPLATE = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<bir xmlns="urn:oid:1.1.19785.0.257.1.7.0">
    <bir-info integrity="false" creation-date="{creation_date_compact}"><index>0</index></bir-info>
    <bir>
        <bir-info integrity="false" creation-date="{creation_date_compact}"><index>0</index></bir-info>
        <bdb-info format-owner="257" format-type="9" encryption="false" creation-date="{creation_date_compact}" type="iris"/>
        <bir>
            <bir-info integrity="false" creation-date="{creation_date_compact}"><index>160200</index></bir-info>
            <bdb-info format-owner="257" format-type="9" encryption="false" creation-date="{creation_date_compact}" subtype="left"/>
            <bdb>{bdb_left}</bdb>
        </bir>
        <bir>
            <bir-info integrity="false" creation-date="{creation_date_compact}"><index>160201</index></bir-info>
            <bdb-info format-owner="257" format-type="9" encryption="false" creation-date="{creation_date_compact}" subtype="right"/>
            <bdb>{bdb_right}</bdb>
        </bir>
    </bir>
</bir>'''


def png_to_jpeg_b64(png_path):
    img = Image.open(png_path)
    if img.mode != 'RGB':
        img = img.convert('RGB')
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=90)
    return base64.b64encode(buf.getvalue()).decode('ascii')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True, help='directory with distinct iris PNG files')
    parser.add_argument('--dest', required=True, help='sample_data directory to write into')
    args = parser.parse_args()

    pngs = sorted(f for f in os.listdir(args.source) if f.lower().endswith('.png'))
    groups = sorted(set(PERSONA_GROUPS.values()))
    if len(pngs) < len(groups):
        print("need at least %d distinct PNGs, found %d" % (len(groups), len(pngs)), file=sys.stderr)
        sys.exit(1)

    # pair each subject's left/right captures: 00002223_dryrun-R_L_01.png and
    # 00002223_dryrun-R_R_01.png belong to the same subject
    subjects = []
    for f in pngs:
        m = re.match(r'(\d+_dryrun-R)_L_(\d+\.png)$', f)
        if m:
            right = m.group(1) + '_R_' + m.group(2)
            if right in pngs:
                subjects.append((f, right))
    groups = sorted(set(PERSONA_GROUPS.values()))
    if len(subjects) < len(groups):
        print("need at least %d subjects with both L and R captures, found %d" % (len(groups), len(subjects)), file=sys.stderr)
        sys.exit(1)

    group_bdb = {}
    for i, g in enumerate(groups):
        left_png, right_png = subjects[i]
        group_bdb[g] = (png_to_jpeg_b64(os.path.join(args.source, left_png)),
                        png_to_jpeg_b64(os.path.join(args.source, right_png)))
        print("group %s <- %s + %s" % (g, left_png, right_png))

    # write one cbeff per persona that needs one, named by its UUID reference
    # id (the kit serves /abis/cbeff/<reference_id> from the file name), and
    # rebuild persona_data.json with the same ids
    personas = []
    for persona, g in sorted(PERSONA_GROUPS.items()):
        reference_id = stable_uuid(persona)
        out = os.path.join(args.dest, reference_id + '.xml')
        with open(out, 'w') as f:
            f.write(TEMPLATE.format(
                creation_date_compact='20260101T000000Z',
                bdb_left=group_bdb[g][0],
                bdb_right=group_bdb[g][1],
            ))
        personas.append({'name': persona, 'reference_id': reference_id})
        print("wrote %s (%s, group %s)" % (out, persona, g))

    for persona, refid in sorted(NO_CBEFF.items()):
        personas.append({'name': persona, 'reference_id': refid})
    personas.sort(key=lambda p: p['name'])
    with open(os.path.join(args.dest, 'persona_data.json'), 'w') as f:
        json.dump(personas, f, indent=4)
        f.write('\n')
    print("wrote persona_data.json (%d personas)" % len(personas))

    print("done: %d cbeff files, %d distinct biometrics" % (len(PERSONA_GROUPS), len(groups)))


if __name__ == '__main__':
    main()
