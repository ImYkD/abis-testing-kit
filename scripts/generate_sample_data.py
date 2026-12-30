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
import io
import os
import re
import sys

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

TEMPLATE = '''<?xml version="1.0" ?>
<BIR>
   <BIRInfo/>
   <BIR>
      <Version>
         <Major>1</Major>
         <Minor>1</Minor>
      </Version>
      <CBEFFVersion>
         <Major>1</Major>
         <Minor>1</Minor>
      </CBEFFVersion>
      <BIRInfo>
         <Integrity>false</Integrity>
      </BIRInfo>
      <BDBInfo>
         <Format>
            <Organization>Mosip</Organization>
            <Type>257</Type>
         </Format>
         <CreationDate>{creation_date}</CreationDate>
         <Type>IRIS</Type>
         <Subtype>{subtype}</Subtype>
         <Level>Raw</Level>
         <Purpose>Enroll</Purpose>
         <Quality>
            <Algorithm>
               <Organization>HMAC</Organization>
               <Organization>SHA-256</Organization>
            </Algorithm>
            <Score>100</Score>
         </Quality>
      </BDBInfo>
      <BDB>{bdb}</BDB>
   </BIR>
</BIR>'''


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

    group_bdb = {}
    group_subtype = {}
    for i, g in enumerate(groups):
        bdb = png_to_jpeg_b64(os.path.join(args.source, pngs[i]))
        group_bdb[g] = bdb
        # alternate Left/Right eye like the original samples
        group_subtype[g] = 'Left Eye' if i % 2 == 0 else 'Right Eye'
        print("group %s <- %s (%s, %d b64 chars)" % (g, pngs[i], group_subtype[g], len(bdb)))

    # write one cbeff per persona that needs one
    for persona, g in sorted(PERSONA_GROUPS.items()):
        reference_id = persona
        out = os.path.join(args.dest, reference_id + '.xml')
        with open(out, 'w') as f:
            f.write(TEMPLATE.format(
                creation_date='2026-01-01 00:00:00.000000',
                subtype=group_subtype[g],
                bdb=group_bdb[g],
            ))
        print("wrote %s (group %s)" % (out, g))

    print("done: %d cbeff files, %d distinct biometrics" % (len(PERSONA_GROUPS), len(groups)))


if __name__ == '__main__':
    main()
