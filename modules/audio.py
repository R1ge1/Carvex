import os
import mmap
import struct
import time

AUDIO_EXTS = ('mp3', 'wav', 'au', 'wma')

class AudioCarver:
    def __init__(self, input_file, output_dir, min_sizes=None):
        self.input_file = input_file
        safe_name = "audio_carver_output"
        self.output_dir = os.path.join(output_dir, safe_name)
        os.makedirs(self.output_dir, exist_ok=True)

        self.min_sizes = min_sizes or {
            'mp3': 1024,
            'wav': 1024,
            'au': 512,
            'wma': 1024
        }

    def _open_mmap(self):
        f = open(self.input_file, "rb")
        try:
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            return f, mm
        except Exception:
            f.seek(0)
            data = f.read()
            f.close()
            return None, data

    def carve(self):
        fh, data = self._open_mmap()
        try:
            results = []
            results += self._carve_wav(data)
            results += self._carve_wma(data)
            results += self._carve_au(data)
            results += self._carve_mp3(data)
            return results
        finally:
            if isinstance(data, mmap.mmap):
                try:
                    data.close()
                except:
                    pass
            if fh:
                try:
                    fh.close()
                except:
                    pass

    # ---------- helpers ----------
    def _save_bytes(self, bs, ext, idx):
        filename = os.path.join(self.output_dir, f"audio{idx+1}.{ext}")
        with open(filename, "wb") as out:
            out.write(bs)
        return filename

    def _all_header_positions(self, data):
        sigs = []
        asf_sig = b"\x30\x26\xB2\x75\x8E\x66\xCF\x11"
        candidates = [b"RIFF", b".snd", b"ID3", asf_sig]
        for sig in candidates:
            start = 0
            while True:
                pos = data.find(sig, start)
                if pos == -1:
                    break
                sigs.append(pos)
                start = pos + 1
        start = 0
        while True:
            pos = data.find(b'\xff', start)
            if pos == -1 or pos+1 >= len(data):
                break
            second = data[pos+1]
            if (second & 0xE0) == 0xE0:
                sigs.append(pos)
            start = pos + 1
        sigs = sorted(set([p for p in sigs if p >= 0]))
        return sigs

    def _next_boundary(self, data, current_pos):
        headers = self._all_header_positions(data)
        for h in headers:
            if h > current_pos:
                return h
        return len(data)

    # ---------- validators ----------
    def _is_valid_wav(self, bs):
        if len(bs) < 12:
            return False
        if not bs.startswith(b"RIFF"):
            return False
        if bs[8:12] != b"WAVE":
            return False
        return len(bs) >= self.min_sizes['wav']

    def _is_valid_au(self, bs):
        if len(bs) < 12:
            return False
        if not bs.startswith(b".snd"):
            return False
        try:
            data_size = struct.unpack(">I", bs[8:12])[0]
            if data_size == 0xFFFFFFFF:
                return len(bs) >= self.min_sizes['au']
            return (len(bs) >= self.min_sizes['au']) and (data_size <= len(bs))
        except:
            return False

    def _is_valid_wma(self, bs):
        asf_sig = b"\x30\x26\xB2\x75\x8E\x66\xCF\x11"
        if not bs.startswith(asf_sig):
            return False
        if len(bs) < 24:
            return False
        try:
            size = struct.unpack("<Q", bs[16:24])[0]
            if size == 0 or size > (10**9):
                return len(bs) >= self.min_sizes['wma']
            return len(bs) >= self.min_sizes['wma'] and len(bs) >= size
        except:
            return len(bs) >= self.min_sizes['wma']

    def _is_valid_mp3(self, bs):
        if bs.startswith(b"ID3"):
            return len(bs) >= self.min_sizes['mp3']
        scan_size = min(len(bs), 64 * 1024)
        chunk = bs[:scan_size]
        syncs = 0
        pos = 0
        while True:
            pos = chunk.find(b'\xff', pos)
            if pos == -1 or pos+1 >= len(chunk):
                break
            second = chunk[pos+1]
            if (second & 0xE0) == 0xE0:
                syncs += 1
            pos = pos + 1
            if syncs >= 3:
                break
        return syncs >= 3 and len(bs) >= self.min_sizes['mp3']

    # ---------- WAV Repair Helper ----------
    def _fix_wav_header(self, bs: bytes) -> bytes:
        """Fix RIFF and data chunk sizes so WAV becomes playable."""
        start = bs.find(b"RIFF")
        if start == -1:
            return bs
        bs = bs[start:]  # strip junk before header
        fixed = bytearray(bs)
        if len(fixed) >= 8:
            fixed[4:8] = struct.pack('<I', len(fixed) - 8)
        data_pos = fixed.find(b"data")
        if data_pos != -1 and data_pos + 8 < len(fixed):
            data_size = len(fixed) - (data_pos + 8)
            fixed[data_pos + 4:data_pos + 8] = struct.pack('<I', data_size)
        return bytes(fixed)

    # ---------- carving functions ----------
def _carve_wav(self, data):
    """Fully-validated WAV carving that parses real chunk structure."""
    results = []
    idx = 0
    pos = 0

    while True:
        pos = data.find(b"RIFF", pos)
        if pos == -1:
            break

        if pos + 12 > len(data) or data[pos+8:pos+12] != b"WAVE":
            pos += 4
            continue

        try:
            # Parse RIFF size field
            riff_size = struct.unpack("<I", data[pos+4:pos+8])[0]
            end = pos + 8 + riff_size
            if end > len(data):
                end = len(data)

            # Sequentially parse chunks inside
            offset = pos + 12  # skip RIFF + size + WAVE
            last_valid = offset
            while offset + 8 <= len(data):
                chunk_id = data[offset:offset+4]
                chunk_size = struct.unpack("<I", data[offset+4:offset+8])[0]
                next_offset = offset + 8 + chunk_size
                if next_offset > len(data) or chunk_size <= 0:
                    break
                last_valid = next_offset
                offset = next_offset

                # Stop after "data" chunk (we got full PCM samples)
                if chunk_id == b"data":
                    break

            carved = data[pos:last_valid]
            if self._is_valid_wav(carved):
                carved = self._fix_wav_header(carved)
                saved = self._save_bytes(carved, "wav", idx)
                results.append(saved)
                idx += 1
        except Exception:
            pass

        pos += 4  # move forward to find next RIFF

    return results



    def _carve_au(self, data):
        results = []
        idx = 0
        pos = 0
        while True:
            pos = data.find(b".snd", pos)
            if pos == -1:
                break
            if pos + 12 > len(data):
                break
            try:
                data_offset = struct.unpack(">I", data[pos+4:pos+8])[0]
                data_size = struct.unpack(">I", data[pos+8:pos+12])[0]
                if data_size == 0xFFFFFFFF or data_size == 0:
                    end = min(self._next_boundary(data, pos), len(data))
                else:
                    end = pos + data_offset + data_size
                    if end > len(data):
                        end = len(data)
                carved = data[pos:end]
                if self._is_valid_au(carved):
                    saved = self._save_bytes(carved, "au", idx)
                    results.append(saved)
                    idx += 1
            except Exception:
                pass
            pos = pos + 4
        return results

    def _carve_wma(self, data):
        results = []
        idx = 0
        pos = 0
        asf_sig = b"\x30\x26\xB2\x75\x8E\x66\xCF\x11"
        while True:
            pos = data.find(asf_sig, pos)
            if pos == -1:
                break
            if pos + 24 > len(data):
                break
            try:
                size = struct.unpack("<Q", data[pos+16:pos+24])[0]
                if size == 0 or size > len(data):
                    end = min(self._next_boundary(data, pos), len(data))
                else:
                    end = pos + size
                carved = data[pos:end]
                if self._is_valid_wma(carved):
                    saved = self._save_bytes(carved, "wma", idx)
                    results.append(saved)
                    idx += 1
            except Exception:
                pass
            pos = pos + 8
        return results

    def _parse_id3v2_size(self, data, pos):
        if pos + 10 > len(data):
            return 0
        raw = data[pos+6:pos+10]
        if len(raw) < 4:
            return 0
        size = ((raw[0] & 0x7f) << 21) | ((raw[1] & 0x7f) << 14) | ((raw[2] & 0x7f) << 7) | (raw[3] & 0x7f)
        return 10 + size

    def _carve_mp3(self, data):
        results = []
        idx = 0
        starts = []
        start = 0
        while True:
            p = data.find(b"ID3", start)
            if p == -1:
                break
            starts.append(("id3", p))
            start = p + 3
        start = 0
        while True:
            p = data.find(b'\xff', start)
            if p == -1 or p+1 >= len(data):
                break
            second = data[p+1]
            if (second & 0xE0) == 0xE0:
                starts.append(("frame", p))
            start = p + 1

        unique_positions = sorted(set([p for (_, p) in starts]))
        for pos in unique_positions:
            next_boundary = self._next_boundary(data, pos)
            if data[pos:pos+3] == b"ID3":
                tag_total = self._parse_id3v2_size(data, pos)
                tentative_end = pos + tag_total
                after = self._next_boundary(data, pos+1)
                end = max(tentative_end, min(after, len(data)))
            else:
                end = next_boundary
            if end <= pos:
                continue
            carved = data[pos:end]
            if self._is_valid_mp3(carved):
                saved = self._save_bytes(carved, "mp3", idx)
                results.append(saved)
                idx += 1
        return results


def main():
    import sys
    if len(sys.argv) < 3:
        print("Usage: python -m modules.audio_carver infile.dd output_dir")
        return
    infile = sys.argv[1]
    outdir = sys.argv[2]
    carver = AudioCarver(infile, outdir)
    results = carver.carve()
    print("Recovered files:")
    for r in results:
        print("  ", r)

if __name__ == "__main__":
    main()
