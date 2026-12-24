/* Sound design for the short, synthesized in the browser.

   No audio assets besides the nine narration takes: room tone, TV hiss, radio
   static, birds, water and the knocks on the door are all built from noise
   buffers and oscillators, then mixed from the same state that drives the
   picture. */

export type MixState = {
  shotId: string;
  local: number;
  tv: number;
  radio: number;
  water: number;
  birds: number;
  wind: number;
  muted: boolean;
};

type Track = { start: number; buffer: AudioBuffer; source: AudioBufferSourceNode | null };

const BIRD_SHOTS = new Set(["passaros", "silencio"]);

export class FilmAudio {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private sfxGain: GainNode | null = null;
  private voiceGain: GainNode | null = null;
  private recordDest: MediaStreamAudioDestinationNode | null = null;
  private noiseBuffer: AudioBuffer | null = null;

  private beds: {
    room: GainNode;
    tv: GainNode;
    radio: GainNode;
    wind: GainNode;
    water: GainNode;
    drone: GainNode;
  } | null = null;

  private tracks: Track[] = [];
  private started = false;
  private starting: Promise<void> | null = null;
  private muted = false;
  private nextBird = 0;
  private nextDrip = 0;
  private lastKnock = -1;
  private activeShot = "";

  get ready() {
    return this.started;
  }

  async start(voices: { src: string; start: number }[]) {
    if (this.started) return;
    if (this.starting) return this.starting;
    this.starting = this.boot(voices);
    try {
      await this.starting;
    } finally {
      this.starting = null;
    }
  }

  private async boot(voices: { src: string; start: number }[]) {
    const Ctor = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    const ctx = new Ctor();
    this.ctx = ctx;
    if (ctx.state === "suspended") await ctx.resume();

    this.masterGain = ctx.createGain();
    this.masterGain.gain.value = this.muted ? 0 : 0.9;
    this.masterGain.connect(ctx.destination);

    this.sfxGain = ctx.createGain();
    this.sfxGain.gain.value = 0.9;
    this.sfxGain.connect(this.masterGain);

    this.voiceGain = ctx.createGain();
    this.voiceGain.gain.value = 1;
    this.voiceGain.connect(this.masterGain);

    const noise = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
    const data = noise.getChannelData(0);
    let last = 0;
    for (let i = 0; i < data.length; i += 1) {
      const white = Math.random() * 2 - 1;
      last = (last + 0.02 * white) / 1.02;
      data[i] = last * 3.5;
    }
    this.noiseBuffer = noise;

    const whiteNoise = ctx.createBuffer(1, ctx.sampleRate * 2, ctx.sampleRate);
    const white = whiteNoise.getChannelData(0);
    for (let i = 0; i < white.length; i += 1) white[i] = Math.random() * 2 - 1;

    const loop = (buffer: AudioBuffer) => {
      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.loop = true;
      source.start();
      return source;
    };

    // Room tone: dark, slightly alive.
    const roomGain = ctx.createGain();
    roomGain.gain.value = 0.075;
    const roomFilter = ctx.createBiquadFilter();
    roomFilter.type = "lowpass";
    roomFilter.frequency.value = 260;
    loop(noise).connect(roomFilter).connect(roomGain).connect(this.sfxGain);

    // Television hiss.
    const tvGain = ctx.createGain();
    tvGain.gain.value = 0;
    const tvFilter = ctx.createBiquadFilter();
    tvFilter.type = "bandpass";
    tvFilter.frequency.value = 3400;
    tvFilter.Q.value = 0.7;
    loop(whiteNoise).connect(tvFilter).connect(tvGain).connect(this.sfxGain);

    // Radio static: narrower, with a wobble.
    const radioGain = ctx.createGain();
    radioGain.gain.value = 0;
    const radioFilter = ctx.createBiquadFilter();
    radioFilter.type = "bandpass";
    radioFilter.frequency.value = 1500;
    radioFilter.Q.value = 1.8;
    const radioWobble = ctx.createOscillator();
    radioWobble.frequency.value = 0.7;
    const radioWobbleGain = ctx.createGain();
    radioWobbleGain.gain.value = 380;
    radioWobble.connect(radioWobbleGain).connect(radioFilter.frequency);
    radioWobble.start();
    loop(whiteNoise).connect(radioFilter).connect(radioGain).connect(this.sfxGain);

    // Wind outside the windows.
    const windGain = ctx.createGain();
    windGain.gain.value = 0.05;
    const windFilter = ctx.createBiquadFilter();
    windFilter.type = "lowpass";
    windFilter.frequency.value = 460;
    loop(noise).connect(windFilter).connect(windGain).connect(this.sfxGain);

    // Water.
    const waterGain = ctx.createGain();
    waterGain.gain.value = 0;
    const waterFilter = ctx.createBiquadFilter();
    waterFilter.type = "bandpass";
    waterFilter.frequency.value = 2500;
    waterFilter.Q.value = 0.5;
    loop(whiteNoise).connect(waterFilter).connect(waterGain).connect(this.sfxGain);

    // A very low drone that only shows up when he is afraid.
    const droneGain = ctx.createGain();
    droneGain.gain.value = 0;
    const droneFilter = ctx.createBiquadFilter();
    droneFilter.type = "lowpass";
    droneFilter.frequency.value = 180;
    for (const [freq, gain] of [
      [41, 0.5],
      [61.5, 0.25],
    ] as const) {
      const osc = ctx.createOscillator();
      osc.type = "sine";
      osc.frequency.value = freq;
      const g = ctx.createGain();
      g.gain.value = gain;
      osc.connect(g).connect(droneFilter);
      osc.start();
    }
    droneFilter.connect(droneGain).connect(this.sfxGain);

    this.beds = { room: roomGain, tv: tvGain, radio: radioGain, wind: windGain, water: waterGain, drone: droneGain };

    this.recordDest = ctx.createMediaStreamDestination();
    this.masterGain.connect(this.recordDest);

    this.tracks = await Promise.all(
      voices.map(async (voice) => {
        const response = await fetch(voice.src);
        const bytes = await response.arrayBuffer();
        const buffer = await ctx.decodeAudioData(bytes);
        return { start: voice.start, buffer, source: null };
      }),
    );

    this.started = true;
  }

  setMuted(muted: boolean) {
    this.muted = muted;
    if (this.ctx && this.masterGain) {
      this.masterGain.gain.setTargetAtTime(muted ? 0 : 0.9, this.ctx.currentTime, 0.05);
    }
  }

  get stream() {
    return this.recordDest?.stream ?? null;
  }

  private stopVoices() {
    for (const track of this.tracks) {
      if (track.source) {
        try {
          track.source.stop();
        } catch {
          /* already stopped */
        }
        track.source.disconnect();
        track.source = null;
      }
    }
  }

  silence() {
    this.stopVoices();
    this.lastKnock = -1;
  }

  /** Pause the whole mix, beds included — used when the picture stops. */
  suspend() {
    this.stopVoices();
    this.lastKnock = -1;
    if (!this.ctx || !this.beds) return;
    const now = this.ctx.currentTime;
    for (const node of Object.values(this.beds)) node.gain.setTargetAtTime(0, now, 0.07);
  }

  update(state: MixState, time: number, prev: number) {
    const ctx = this.ctx;
    if (!ctx || !this.beds) return;
    const now = ctx.currentTime;
    const smooth = (node: GainNode, value: number, tc = 0.12) => node.gain.setTargetAtTime(value, now, tc);

    smooth(this.beds.room, 0.07 + state.radio * 0.01);
    smooth(this.beds.tv, Math.min(0.16, state.tv * 0.075));
    smooth(this.beds.radio, Math.min(0.14, state.radio * 0.09));
    smooth(this.beds.wind, 0.035 * state.wind);
    smooth(this.beds.water, state.water * 0.09);
    smooth(this.beds.drone, state.shotId === "silencio" || state.shotId === "venda" ? 0.11 : 0.03, 0.5);

    // Narration, aligned to film time.
    for (const track of this.tracks) {
      const local = time - track.start;
      const inside = local >= 0 && local < track.buffer.duration;
      if (inside && !track.source) {
        const source = ctx.createBufferSource();
        source.buffer = track.buffer;
        source.connect(this.voiceGain ?? ctx.destination);
        source.start(now, local);
        track.source = source;
      } else if (!inside && track.source) {
        try {
          track.source.stop();
        } catch {
          /* no-op */
        }
        track.source.disconnect();
        track.source = null;
      }
    }

    // Birds: chirps while they are still there.
    if (state.shotId !== this.activeShot) {
      this.activeShot = state.shotId;
      this.nextBird = time + 0.4;
      this.nextDrip = time + 0.4;
    }
    const birdAlive =
      BIRD_SHOTS.has(state.shotId) && state.birds > 0.15 && !(state.shotId === "silencio" && state.local > 2.0);
    if (birdAlive && time >= this.nextBird) {
      this.chirp();
      this.nextBird = time + 0.45 + Math.random() * 1.5;
    }
    if (!birdAlive) this.nextBird = Math.max(this.nextBird, time + 0.3);

    if (state.water > 0.2 && time >= this.nextDrip) {
      this.drip();
      this.nextDrip = time + 0.55 + Math.random() * 0.9;
    }

    // Knocks on the door.
    if (state.shotId === "silencio") {
      const knockTimes = [6.2, 7.15, 8.1];
      for (let i = 0; i < knockTimes.length; i += 1) {
        const at = knockTimes[i];
        if (prev < at && time >= at && this.lastKnock !== i) {
          this.lastKnock = i;
          this.knock(0.9 - i * 0.08);
        }
      }
    }
  }

  private chirp() {
    const ctx = this.ctx;
    if (!ctx || !this.sfxGain) return;
    const now = ctx.currentTime;
    const panner = ctx.createStereoPanner();
    panner.pan.value = (Math.random() - 0.5) * 0.9;
    const out = ctx.createGain();
    out.gain.value = 0.075;
    out.connect(panner).connect(this.sfxGain);
    const base = 2400 + Math.random() * 1600;
    const notes = 2 + Math.floor(Math.random() * 3);
    for (let i = 0; i < notes; i += 1) {
      const start = now + i * 0.075 + Math.random() * 0.02;
      const osc = ctx.createOscillator();
      osc.type = "sine";
      const gain = ctx.createGain();
      const peak = 0.5 + Math.random() * 0.4;
      gain.gain.setValueAtTime(0, start);
      gain.gain.linearRampToValueAtTime(peak, start + 0.012);
      gain.gain.exponentialRampToValueAtTime(0.001, start + 0.075);
      osc.frequency.setValueAtTime(base * (0.9 + Math.random() * 0.3), start);
      osc.frequency.exponentialRampToValueAtTime(base * 1.35, start + 0.05);
      osc.connect(gain).connect(out);
      osc.start(start);
      osc.stop(start + 0.09);
    }
  }

  private drip() {
    const ctx = this.ctx;
    if (!ctx || !this.sfxGain) return;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(1200 + Math.random() * 500, now);
    osc.frequency.exponentialRampToValueAtTime(500, now + 0.12);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(0.05, now + 0.005);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.18);
    osc.connect(gain).connect(this.sfxGain);
    osc.start(now);
    osc.stop(now + 0.2);
  }

  private knock(strength = 1) {
    const ctx = this.ctx;
    if (!ctx || !this.sfxGain || !this.noiseBuffer) return;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const oscGain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(96, now);
    osc.frequency.exponentialRampToValueAtTime(42, now + 0.16);
    oscGain.gain.setValueAtTime(0.0001, now);
    oscGain.gain.linearRampToValueAtTime(0.5 * strength, now + 0.008);
    oscGain.gain.exponentialRampToValueAtTime(0.0001, now + 0.24);
    osc.connect(oscGain).connect(this.sfxGain);
    osc.start(now);
    osc.stop(now + 0.3);

    const burst = ctx.createBufferSource();
    burst.buffer = this.noiseBuffer;
    const filter = ctx.createBiquadFilter();
    filter.type = "lowpass";
    filter.frequency.value = 900;
    const burstGain = ctx.createGain();
    burstGain.gain.setValueAtTime(0.28 * strength, now);
    burstGain.gain.exponentialRampToValueAtTime(0.0001, now + 0.12);
    burst.connect(filter).connect(burstGain).connect(this.sfxGain);
    burst.start(now, Math.random());
    burst.stop(now + 0.14);
  }

  dispose() {
    this.stopVoices();
    try {
      void this.ctx?.close();
    } catch {
      /* no-op */
    }
    this.ctx = null;
    this.started = false;
  }
}
