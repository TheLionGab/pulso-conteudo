import React from 'react';
import { Composition, continueRender, delayRender, registerRoot, useCurrentFrame } from 'remotion';
import { FPS, H, W } from '../src/lib';
import { PulsoBrasil } from '../src/PulsoBrasil';
import type { Props } from '../src/tipos';

// Régua do teste visual (testes/visual.py): as cenas de verdade, sem mudar nada nelas. Cada quadro manda pelo console
// onde está cada texto e cada card, com cor, tamanho e opacidade finais. Com semTexto, o mesmo quadro sai sem as
// letras: é o fundo contra o qual o contraste é medido.
const caixa = (r: DOMRect) => [r.left, r.top, r.right, r.bottom].map((v) => Math.round(v * 10) / 10);

const opacidade = (el: Element | null): number => {
  let o = 1;
  for (let e = el; e; e = e.parentElement) o *= Number(getComputedStyle(e).opacity);
  return o;
};

/** "legenda" e "progresso" são as camadas fixas por cima das cenas (zIndex 10 e 20, em chrome.tsx). */
const parte = (el: Element | null): string => {
  for (let e = el; e; e = e.parentElement) {
    const z = getComputedStyle(e).zIndex;
    if (z === '10') return 'legenda';
    if (z === '20') return 'progresso';
  }
  return 'cena';
};

const escala = (el: Element) => {
  if (el instanceof SVGGraphicsElement) return el.getScreenCTM()?.d ?? 1;
  const h = el as HTMLElement;
  return h.offsetHeight ? h.getBoundingClientRect().height / h.offsetHeight : 1;
};

const medir = (raiz: HTMLElement) => {
  const textos = [];
  const andar = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
  for (let no = andar.nextNode(); no; no = andar.nextNode()) {
    const el = no.parentElement;
    const texto = no.textContent?.trim();
    if (!el || !texto || el.tagName === 'STYLE') continue;
    const faixa = document.createRange();
    faixa.selectNodeContents(no);
    const css = getComputedStyle(el);
    textos.push({
      texto, parte: parte(el), opacidade: opacidade(el), tamanho: parseFloat(css.fontSize) * escala(el),
      cor: el instanceof SVGElement ? css.fill : css.color, linhas: [...faixa.getClientRects()].map(caixa),
    });
  }
  const cards = [...raiz.querySelectorAll('div')].filter((d) => {
    const css = getComputedStyle(d);
    return parseFloat(css.borderTopWidth) >= 1 && parseFloat(css.borderTopLeftRadius) >= 24 && parte(d) === 'cena';
  }).map((d) => ({ caixa: caixa(d.getBoundingClientRect()), opacidade: opacidade(d) }));
  return { textos, cards };
};

type MedidaProps = Props & { semTexto: boolean };

const Medida: React.FC<MedidaProps> = ({ semTexto, ...props }) => {
  const quadro = useCurrentFrame();
  const raiz = React.useRef<HTMLDivElement>(null);
  const [espera] = React.useState(() => delayRender('fontes'));
  const [pronto, setPronto] = React.useState(false);
  React.useEffect(() => {
    // a cena mede a própria altura ao montar: só monta com a Inter carregada
    Promise.all([500, 600, 700, 800, 900].map((peso) => document.fonts.load(`${peso} 40px Inter`, 'Ação 0'))).then(() => setPronto(true));
  }, []);
  React.useLayoutEffect(() => {
    if (!pronto || !raiz.current) return;
    if (!semTexto) console.log(`MEDIDA ${JSON.stringify({ quadro, ...medir(raiz.current) })}`);
    continueRender(espera);
  }, [espera, pronto, quadro, semTexto]);
  return (
    <div ref={raiz}>
      {semTexto && <style>{'* { color: transparent !important; text-shadow: none !important; } svg text { fill: transparent !important; stroke: transparent !important; }'}</style>}
      {pronto && <PulsoBrasil {...props} />}
    </div>
  );
};

const vazio: MedidaProps = {
  episodio: { cabecalho: '', cenas: [], cta_final: '' },
  timeline: { duracao: 1, cenas: {}, palavras: [], legendas: [] }, capa: false, semTexto: false,
};

registerRoot(() => (
  <Composition id="Medida" component={Medida} defaultProps={vazio} durationInFrames={FPS} fps={FPS} width={W} height={H}
    calculateMetadata={({ props }) => ({ durationInFrames: Math.ceil(props.timeline.duracao * FPS) })} />
));
