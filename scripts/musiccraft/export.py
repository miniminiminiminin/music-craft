"""Score -> Standard MIDI File (type 1) and DAWproject (.dawproject, the open interchange format
that DAWs import).

The exports carry the *performed* timing (swing and feel applied, humanization off), so a
host plays the groove the composer meant, and the written grid stays in the score JSON.
"""
from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from .instruments import info
from .score import TempoMap, swing_beat

PPQ = 960


def _vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def _track_chunk(events: list[tuple[int, bytes]]) -> bytes:
    events.sort(key=lambda e: (e[0], 0 if e[1][0] & 0xF0 == 0x80 else 1))
    data, last = bytearray(), 0
    for tick, msg in events:
        data += _vlq(tick - last) + msg
        last = tick
    data += _vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


def _performed_beats(s: dict, t: dict):
    sw = s.get("swing", 0.5)
    if t.get("swing") is False:
        sw = 0.5
    elif isinstance(t.get("swing"), (int, float)) and not isinstance(t.get("swing"), bool):
        sw = float(t["swing"])
    tm = TempoMap(s["tempo"])
    feel_s = float(t.get("feel_ms", 0.0)) / 1000.0
    rows = []
    for n in t["_notes"]:
        nsw = 0.5 if n.extra.get("straight") else sw
        b0 = swing_beat(n.beat, nsw)
        b1 = swing_beat(n.beat + n.length, nsw)
        shift = feel_s * tm.bpm_at(b0) / 60.0  # feel is a time offset; convert at the local tempo
        rows.append([max(0.0, b0 + shift), max(1 / PPQ, b1 - b0), n.pitch, n.vel, bool(n.extra.get("slur"))])
    rows.sort(key=lambda r: r[0])
    # a slurred note overlaps its predecessor slightly: sampled string and wind libraries read an
    # overlap as legato
    for i, r in enumerate(rows):
        if not r[4]:
            continue
        prev = next((rows[k][0] for k in range(i - 1, -1, -1) if r[0] - rows[k][0] > 0.05), None)
        if prev is None:
            continue
        for q in rows[:i]:  # every note of the previous chord group (a double stop slurs as a whole)
            if abs(q[0] - prev) < 0.05:
                q[1] = max(q[1], r[0] - q[0] + 0.06)
    for b0, ln, p, v, _ in rows:
        yield b0, ln, p, v


def to_midi(s: dict, path) -> Path:
    tm = TempoMap(s["tempo"])
    meter = s.get("meter", [4, 4])
    conductor = []
    for b, bpm in tm.pts:
        conductor.append((int(round(b * PPQ)), b"\xff\x51\x03" + int(60_000_000 / bpm).to_bytes(3, "big")))
    dd = {1: 0, 2: 1, 4: 2, 8: 3, 16: 4}[int(meter[1])]
    conductor.append((0, bytes([0xFF, 0x58, 0x04, int(meter[0]), dd, 24, 8])))
    title = s.get("title", "song").encode("utf-8")
    conductor.append((0, b"\xff\x03" + _vlq(len(title)) + title))
    for sec in s.get("sections", []):
        from .score import bar_beat
        txt = sec["name"].encode("utf-8")
        conductor.append((int(bar_beat(sec["bar"], 1, tuple(meter)) * PPQ), b"\xff\x06" + _vlq(len(txt)) + txt))
    chunks = [_track_chunk(conductor)]
    ch_next = 0
    for t in s["tracks"]:
        meta = info(t["instrument"])
        if meta["drum"]:
            ch = 9
        else:
            ch = ch_next
            ch_next += 1
            if ch_next == 9:
                ch_next = 10
        ev = []
        nm = t["name"].encode("utf-8")
        ev.append((0, b"\xff\x03" + _vlq(len(nm)) + nm))
        if not meta["drum"]:
            ev.append((0, bytes([0xC0 | ch, meta["gm_program"] & 0x7F])))
        pan = int(round(64 + float(t.get("pan", 0)) * 63))
        ev.append((0, bytes([0xB0 | ch, 10, max(0, min(127, pan))])))
        for b0, ln, p, v in _performed_beats(s, t):
            on = int(round(b0 * PPQ))
            off = max(on + 1, int(round((b0 + ln) * PPQ)) - 1)
            ev.append((on, bytes([0x90 | ch, p & 0x7F, max(1, min(127, v))])))
            ev.append((off, bytes([0x80 | ch, p & 0x7F, 0])))
        for a, b in t.get("pedal", []):  # sustain pedal as CC64
            ev.append((int(round(a * PPQ)), bytes([0xB0 | ch, 64, 127])))
            ev.append((max(int(round(a * PPQ)) + 1, int(round(b * PPQ)) - 2), bytes([0xB0 | ch, 64, 0])))
        chunks.append(_track_chunk(ev))
    hdr = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ)
    path = Path(path)
    path.write_bytes(hdr + b"".join(chunks))
    return path


COLORS = ["#d9a441", "#4f8fc0", "#c0504f", "#5aa469", "#8e6bbf", "#c27c3a", "#3fa7a3", "#b5577f"]


def to_dawproject(s: dict, path) -> Path:
    """Write project.xml + metadata.xml into a .dawproject zip (format version 1.0)."""
    ids = iter(range(1, 1_000_000))

    def nid():
        return f"id{next(ids)}"

    tm = TempoMap(s["tempo"])
    meter = s.get("meter", [4, 4])
    master_ch = nid()
    tempo_id = nid()
    tracks_xml, lanes_xml = [], []
    for i, t in enumerate(s["tracks"]):
        tid, cid = nid(), nid()
        vol = 10 ** (float(t.get("gain_db", 0)) / 20) * 0.7
        pan = 0.5 + float(t.get("pan", 0)) / 2
        tracks_xml.append(
            f'    <Track contentType="notes" loaded="true" id="{tid}" name="{escape(t["name"])}" color="{COLORS[i % len(COLORS)]}">\n'
            f'      <Channel audioChannels="2" destination="{master_ch}" role="regular" solo="false" id="{cid}">\n'
            f'        <Mute value="false" id="{nid()}" name="Mute"/>\n'
            f'        <Pan max="1.000000" min="0.000000" unit="normalized" value="{pan:.6f}" id="{nid()}" name="Pan"/>\n'
            f'        <Volume max="2.000000" min="0.000000" unit="linear" value="{vol:.6f}" id="{nid()}" name="Volume"/>\n'
            f'      </Channel>\n    </Track>')
        notes = list(_performed_beats(s, t))
        if not notes:
            continue
        end = max(b + l for b, l, _, _ in notes)
        note_xml = "\n".join(
            f'              <Note time="{b:.6f}" duration="{l:.6f}" channel="{9 if info(t["instrument"])["drum"] else 0}" key="{p}" vel="{v / 127:.6f}" rel="0.500000"/>'
            for b, l, p, v in notes)
        lanes_xml.append(
            f'      <Lanes track="{tid}" id="{nid()}">\n'
            f'        <Clips id="{nid()}">\n'
            f'          <Clip time="0.000000" duration="{end:.6f}" playStart="0.000000" name="{escape(t["name"])}">\n'
            f'            <Notes id="{nid()}">\n{note_xml}\n            </Notes>\n'
            f'          </Clip>\n        </Clips>\n      </Lanes>')
    markers = "\n".join(
        f'        <Marker time="{_bb(sec["bar"], meter):.6f}" name="{escape(sec["name"])}"/>' for sec in s.get("sections", []))
    tempo_pts = "\n".join(f'        <RealPoint time="{b:.6f}" value="{bpm:.6f}"/>' for b, bpm in tm.pts)
    xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Project version="1.0">
  <Application name="music-craft" version="1.0"/>
  <Transport>
    <Tempo max="666.000000" min="{min(20.0, min(b for _, b in tm.pts)):.6f}" unit="bpm" value="{tm.pts[0][1]:.6f}" id="{tempo_id}" name="Tempo"/>
    <TimeSignature denominator="{int(meter[1])}" numerator="{int(meter[0])}" id="{nid()}"/>
  </Transport>
  <Structure>
{chr(10).join(tracks_xml)}
    <Track contentType="audio notes" loaded="true" id="{nid()}" name="Master">
      <Channel audioChannels="2" role="master" solo="false" id="{master_ch}">
        <Mute value="false" id="{nid()}" name="Mute"/>
        <Pan max="1.000000" min="0.000000" unit="normalized" value="0.500000" id="{nid()}" name="Pan"/>
        <Volume max="2.000000" min="0.000000" unit="linear" value="1.000000" id="{nid()}" name="Volume"/>
      </Channel>
    </Track>
  </Structure>
  <Arrangement id="{nid()}">
    <TempoAutomation id="{nid()}">
      <Target parameter="{tempo_id}"/>
{tempo_pts}
    </TempoAutomation>
    <Markers id="{nid()}">
{markers}
    </Markers>
    <Lanes timeUnit="beats" id="{nid()}">
{chr(10).join(lanes_xml)}
    </Lanes>
  </Arrangement>
</Project>
'''
    if len(tm.pts) == 1:  # a single tempo needs no automation lane
        import re
        xml = re.sub(r"    <TempoAutomation.*?</TempoAutomation>\n", "", xml, flags=re.S)
    if not s.get("sections"):
        import re
        xml = re.sub(r"    <Markers.*?</Markers>\n", "", xml, flags=re.S)
    meta = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<MetaData>
  <Title>{escape(s.get("title", "song"))}</Title>
  <Artist>{escape(s.get("artist", ""))}</Artist>
  <Comment>{escape(s.get("comment", ""))}</Comment>
</MetaData>
'''
    path = Path(path)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("metadata.xml", meta)
        z.writestr("project.xml", xml)
    return path


def _bb(bar, meter):
    from .score import bar_beat
    return bar_beat(bar, 1, tuple(meter))
