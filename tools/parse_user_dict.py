import struct
import sys

def parse_user_dict(filepath):
    with open(filepath, 'rb') as f:
        data = f.read()

    version = struct.unpack_from('<I', data, 0)[0]
    print(f"Version: 0x{version:08X}")
    if version != 0x0ABCDEF0:
        print("Warning: Version mismatch!")

    # Dict Info is at the end.
    # Let's read the last 36 bytes (with sync_count) or 32 bytes.
    # Try 36 first.
    info_size = 36
    info_offset = len(data) - info_size
    info_tuple = struct.unpack_from('<8Ii', data, info_offset)
    
    (reclaim_ratio, limit_lemma_count, limit_lemma_size, lemma_count, 
     lemma_size, free_count, free_size, sync_count, total_nfreq) = info_tuple
    
    print(f"info (36b): count={lemma_count}, size={lemma_size}")

    # The layout:
    # 4 bytes: version
    # lemma_size bytes: Lemmas data
    # (lemma_count) * 4 bytes: offsets by splid
    # (lemma_count) * 4 bytes: offsets by lemma (if PREDICT_ENABLED)
    # (lemma_count) * 4 bytes: scores
    # (lemma_count) * 4 bytes: new adds (if SYNC_ENABLED)
    
    offset = 4
    for i in range(min(lemma_count, 20)):
        if offset >= 4 + lemma_size:
            break
        spare, nchar = struct.unpack_from('<BB', data, offset)
        offset += 2
        
        splids = struct.unpack_from(f'<{nchar}H', data, offset)
        offset += 2 * nchar
        
        lemma_utf16 = struct.unpack_from(f'<{nchar}H', data, offset)
        offset += 2 * nchar
        
        word = ''.join(chr(c) for c in lemma_utf16)
        print(f"[{i}] nchar={nchar} word={word} splids={splids} spare={spare}")

if __name__ == '__main__':
    parse_user_dict(sys.argv[1])
