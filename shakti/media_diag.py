"""Metadata only: inbound RTP samples for the customer's audio track."""
import asyncio,math,time
from livekit import rtc

def numeric(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)

def inbound_values(stats):
    for item in stats:
        if not item.HasField("inbound_rtp"):continue
        x=item.inbound_rtp
        if x.stream.kind not in ("audio",""):continue
        # The SDK proto may provide zero for unsupported fields. Retain counters,
        # never interpret zero alone as proof of no speech.
        return {"packets":x.received.packets_received,"lost":x.received.packets_lost,
                "bytes":x.inbound.bytes_received,"samples":x.inbound.total_samples_received,
                "energy":x.inbound.total_audio_energy,"level":x.inbound.audio_level,
                "concealed":x.inbound.concealed_samples,"jitter_ms":round(x.received.jitter*1000,2)}
    return {}

async def monitor(participant,rows,started,flow):
    while len(rows)<330:
        row={"elapsed_ms":round((time.monotonic()-started)*1000),"step":flow.step}
        try:
            pub=next((p for p in participant.track_publications.values()
                      if isinstance(p.track,rtc.RemoteAudioTrack)),None)
            row["track"]="present" if pub else "missing"
            if pub:
                row["muted"]=bool(pub.muted)
                values=inbound_values(await asyncio.wait_for(pub.track.get_stats(),timeout=.8))
                row.update({k:v for k,v in values.items() if numeric(v)})
                if not values:row["stats"]="unavailable"
        except asyncio.CancelledError:raise
        except Exception as e:row["stats"]="unavailable"
        rows.append(row)
        await asyncio.sleep(2)
