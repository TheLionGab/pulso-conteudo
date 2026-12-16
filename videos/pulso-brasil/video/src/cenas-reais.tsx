import React from 'react';
import { AbsoluteFill, Loop, OffthreadVideo, Sequence, staticFile } from 'remotion';
import { FPS, janela } from './lib';
import type { Cena, Timeline } from './tipos';

const CLIPE = 8;
const LENTO_MAX = 0.8;
const FADE = 0.5;
const TAKE_MIN = 3.5; // segundos: cena curta demais para dividir fica com menos takes

type Trecho = { arquivo: string; de: number; ate: number };

// a cena longa troca de take no meio, com fusão; o texto continua o mesmo
const trechos = (cenas: Cena[], timeline: Timeline): Trecho[] => cenas.flatMap((cena, i) => {
  if (!cena.clipe) return [];
  const { s, e } = timeline.cenas[cena.id];
  const takes = [cena.clipe, ...(cena.clipes_extra ?? [])].slice(0, Math.max(1, Math.floor((e - s) / TAKE_MIN)));
  const passo = (e - s) / takes.length;
  return takes.map((arquivo, j) => ({
    arquivo,
    de: i === 0 && j === 0 ? 0 : Math.max(0, s + j * passo - FADE / 2),
    ate: Math.min(s + (j + 1) * passo + FADE / 2, timeline.duracao),
  }));
});

const Clipe: React.FC<{ tr: Trecho; t: number }> = ({ tr, t }) => {
  const dur = tr.ate - tr.de;
  const rate = Math.min(1, Math.max(LENTO_MAX, CLIPE / dur));
  // primeiro clipe já entra visível: o quadro 0 é o que aparece no feed antes de a pessoa decidir parar
  const o = janela(t, tr.de === 0 ? -FADE : tr.de, tr.ate, FADE, FADE);
  const k = Math.max(0, Math.min(1, (t - tr.de) / dur));
  return (
    <Sequence from={Math.round(tr.de * FPS)} durationInFrames={Math.max(1, Math.round(tr.ate * FPS) - Math.round(tr.de * FPS))} layout="none">
      <AbsoluteFill style={{ opacity: o }}>
        <Loop layout="none" durationInFrames={Math.floor(CLIPE * FPS / rate)}>
          <OffthreadVideo
            src={staticFile(`cenas/${tr.arquivo}.mp4`)}
            muted
            playbackRate={rate}
            style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${1.04 + 0.05 * k})`, filter: 'saturate(0.88) brightness(0.85)' }}
          />
        </Loop>
      </AbsoluteFill>
    </Sequence>
  );
};

export const CenasReais: React.FC<{ t: number; cenas: Cena[]; timeline: Timeline }> = ({ t, cenas, timeline }) => {
  const lst = trechos(cenas, timeline);
  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      {lst.map((tr, i) => (
        <Clipe key={`${tr.arquivo}-${i}`} tr={tr} t={t} />
      ))}
      {/* escurece o cabeçalho e a faixa da legenda; o meio deixa a filmagem aparecer (texto tem card ou sombra) */}
      <AbsoluteFill style={{ background: 'linear-gradient(180deg, rgba(5,7,10,0.8) 0%, rgba(5,7,10,0.5) 30%, rgba(5,7,10,0.28) 55%, rgba(5,7,10,0.45) 75%, rgba(5,7,10,0.7) 100%)' }} />
    </AbsoluteFill>
  );
};
