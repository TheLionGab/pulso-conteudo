import React from 'react';
import { C, Camada, FONT, PLACA, ate, clamp01, pathDe, pop, prog } from './lib';
import { MapaBR } from './MapaBR';
import { ALTURA_CENA, BEAT, LogoMarca, TOPO_CENA } from './chrome';
import type { Cena, Janela, Palavra, Tom } from './tipos';

/** DESIGN.md, paleta: verde só para alta, vermelho só para queda; número sem direção é neutro. */
const cores: Record<Tom, string> = { verde: C.greenLight, vermelho: C.red, cinza: C.muted, neutro: C.neutro, ouro: C.ouro, azul: C.azul, laranja: C.laranja };
/** Texto solto sobre a filmagem (sem card) precisa de sombra: o meio do quadro é claro. */
const SOMBRA = '0 3px 18px rgba(0,0,0,.85)';
const box: React.CSSProperties = { background: C.card, border: `2px solid ${C.borda}`, borderRadius: 32, padding: '26px 32px', boxShadow: '0 22px 70px rgba(0,0,0,.4)' };
const label: React.CSSProperties = { textShadow: SOMBRA, fontFamily: FONT, fontWeight: 800, fontSize: 28, letterSpacing: 2, color: C.muted, textTransform: 'uppercase' };
const headline: React.CSSProperties = { textShadow: SOMBRA, fontFamily: FONT, fontWeight: 900, fontSize: 72, lineHeight: 1.07, letterSpacing: -1.5, color: C.text };
const linhas: React.CSSProperties = { whiteSpace: 'pre-line' };
/** DESIGN.md regra 8: fonte e data numa linha só, em C.muted, no rodapé do card. */
const Fonte: React.FC<{ children?: string }> = ({ children }) => children
  ? <div style={{ fontFamily: FONT, fontWeight: 600, fontSize: 24, lineHeight: 1.3, color: C.muted, marginTop: 12, ...linhas /* episódio antigo com 2 linhas não perde a ressalva */ }}>{children}</div>
  : null;
const texto: React.CSSProperties = { fontFamily: FONT, lineHeight: 1.3, ...linhas };

/** Valor de um número exibido em pt-BR ("−2,48%", "R$ 145,50", "+4,2%"); null se não for número. */
// Mesma regra de episodio.py (valor_exibido): 1º número do texto; ponto é milhar, vírgula é decimal.
export const valorDe = (s: string): number | null => {
  const m = s.match(/([+\-−]?)\s*(?:R\$|US\$)?\s*(\d[\d.]*(?:,\d+)?)/);
  if (!m) return null;
  const v = Number(m[2].replace(/\./g, '').replace(',', '.'));
  return m[1] === '-' || m[1] === '−' ? -v : v;
};

/** Barras a partir do zero. Parte de um todo (o número é o próprio percentual, ex.: 90,8% da área):
 * escala fixa de 0 a 100%. Senão, proporcionais entre si: largura = |valor| ÷ maior |valor|;
 * com sinais misturados, o zero fica no meio (positivo à direita, negativo à esquerda). */
const larguras = (itens: { numero: string; percentual: number }[]) => {
  const vs = itens.map((i) => valorDe(i.numero));
  // (episodio.py garante número em todo item de barras; o null aqui é só defesa)
  if (vs.some((v) => v === null) || vs.every((v, i) => (v as number) >= 0 && Math.abs((v as number) - itens[i].percentual) <= 0.5)) {
    return { zero: 0, w: itens.map((i) => i.percentual) };
  }
  const num = vs as number[];
  const max = Math.max(...num.map(Math.abs)) || 1;
  const misto = num.some((v) => v < 0) && num.some((v) => v > 0);
  return { zero: misto ? 50 : num.every((v) => v <= 0) ? 100 : 0, w: num.map((v) => (v / max) * (misto ? 50 : 100)) };
};

const Bar: React.FC<{ value: number; color: string; zero?: number; k?: number }> = ({ value, color, zero = 0, k = 1 }) => {
  const w = Math.abs(value) * k;
  const esquerda = value < 0 ? zero - w : zero;
  return (
    <div style={{ position: 'relative', width: '100%', height: 38, borderRadius: 12, background: C.trilho, overflow: 'hidden' }}>
      <div style={{ position: 'absolute', left: `${esquerda}%`, width: `${w}%`, top: 0, bottom: 0, background: color, borderRadius: 12 }} />
      {zero > 0 && zero < 100 && <div style={{ position: 'absolute', left: `calc(${zero}% - 2px)`, width: 4, top: -6, bottom: -6, background: C.neutro }} />}
    </div>
  );
};

const Numero: React.FC<{ valor: string; tamanho: number; cor: string; margem?: string }> = ({ valor, tamanho, cor, margem }) => (
  <div style={{ fontFamily: FONT, fontSize: tamanho, fontWeight: 900, color: cor, textShadow: SOMBRA, letterSpacing: tamanho >= 180 ? -8 : 0, lineHeight: 1.1, margin: margem }}>{valor}</div>
);

const Titulo: React.FC<{ chamada: string; titulo: string; cor: string; primeira?: boolean }> = ({ chamada, titulo, cor, primeira }) => (
  <div style={PLACA}>
    <div style={{ ...label, color: cor }}>{chamada}</div>
    <div style={{ ...headline, ...linhas, marginTop: primeira ? 16 : 18, fontSize: primeira ? 68 : 72 }}>{titulo}</div>
  </div>
);

/** Tamanho que cabe na largura do card: 240 px até 6 caracteres, 160 com 9 (o teto do giro). */
const noCard = (numero: string) => Math.min(240, Math.floor(1440 / numero.length));

const MOEDA = /^R\$/;

type ConteudoProps = { dados: Cena; t: number; inicio: number; cta: string; palavras: Palavra[] };

/** Quando a voz diz o valor do card; sem achar, o card entra com a cena. */
const ditoEm = (numero: string, palavras: Palavra[], inicio: number) =>
  palavras.find((w) => w.s >= inicio - 0.1 && String(w.d).includes(numero))?.s ?? inicio;

const Conteudo: React.FC<ConteudoProps> = ({ dados, t, inicio, cta, palavras }) => {
  switch (dados.tipo) {
    case 'gancho_numero': {
      const cor = cores[dados.cor ?? 'neutro'];
      return <>
        <Titulo {...dados} cor={C.ouro} primeira />
        {/* quadro 0 já mostra o número inteiro (é a capa no feed); o soco de escala só reforça */}
        <div style={{ ...box, borderColor: cor === C.neutro ? C.borda : cor, marginTop: 30 }}>
          <div style={{ transform: `scale(${1 + 0.06 * Math.exp(-4 * Math.max(0, t - inicio)) * Math.cos(9 * Math.max(0, t - inicio))})`, transformOrigin: '0% 50%' }}>
            <Numero valor={dados.numero} tamanho={noCard(dados.numero)} cor={cor} />
          </div>
          {/* a vírgula do número desce além da linha: o rótulo fica abaixo dela */}
          <div style={{ ...label, fontSize: 32, color: C.text, letterSpacing: 1, marginTop: 14 }}>{dados.rotulo}</div>
          {dados.percentual !== undefined && <div style={{ marginTop: 12 }}><Bar value={dados.percentual} color={cor} k={prog(t, inicio + 0.2, 0.8)} /></div>}
          {dados.pergunta && <div style={{ ...texto, marginTop: 18, paddingTop: 16, borderTop: `2px solid ${C.trilho}`, fontWeight: 800, fontSize: 42 }}>{dados.pergunta}</div>}
          <Fonte>{dados.fonte}</Fonte>
        </div>
        {dados.mapa_mt && <div style={{ marginTop: 22 }}><MapaBR altura={440} fracao={{}} rotuloMT={dados.mapa_mt} /></div>}
      </>;
    }
    case 'serie_linha': {
      const valores = dados.pontos.map((p) => p.valor);
      const baixo = Math.min(...valores);
      const alto = Math.max(...valores);
      const pontos: [number, number][] = dados.pontos.map((p, i) => [
        // y do SVG cresce para baixo: o maior valor fica em cima
        i / (valores.length - 1), alto === baixo ? 0.5 : (alto - p.valor) / (alto - baixo),
      ]);
      // Eixo explícito: a linha usa a faixa mínimo–máximo (não começa no zero), então as duas
      // guias mostram o valor de cada extremo e o pico leva data e valor.
      const iPico = valores.indexOf(alto);
      const casas = Math.min(4, Math.max(0, ...valores.map((v) => (String(v).split('.')[1] ?? '').length)));
      const num = (v: number) => v.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
      const X = (x: number) => 30 + x * 640;
      const Y = (y: number) => 60 + y * 300;
      const [px, py] = pontos[iPico];
      const kLinha = prog(t, inicio, 1.2);
      const kPico = prog(t, inicio + 0.9, 0.4);
      return <>
        <Titulo {...dados} cor={C.azul} />
        <div style={{ ...box, borderColor: C.azul, marginTop: 32 }}>
          <svg width="100%" viewBox="0 0 820 420" style={{ opacity: prog(t, inicio, 0.5) }}>
            {/* guia do máximo (o valor vai no rótulo do pico) e do mínimo, com o valor à direita */}
            {[0, 1].map((y) => <line key={y} x1={30} x2={680} y1={Y(y)} y2={Y(y)} stroke={C.borda} strokeWidth={2} strokeDasharray="8 10" />)}
            {alto !== baixo && <text x={790} y={Y(1) + 40} textAnchor="end" fill={C.muted} fontFamily={FONT} fontWeight={700} fontSize={26}>MÍN {num(baixo)}</text>}
            <path d={pathDe(ate(pontos, kLinha), 640, 300)} transform="translate(30 60)" stroke={C.azul} strokeWidth={9} fill="none" strokeLinejoin="round" strokeLinecap="round" />
            {kPico > 0 && <g opacity={kPico}>
              <circle cx={X(px)} cy={Y(py)} r={14} fill={C.ouro} stroke={C.bg} strokeWidth={4} />
              <text x={Math.min(Math.max(X(px), 130), 560)} y={Y(py) - 26} textAnchor="middle" fill={C.ouro} fontFamily={FONT} fontWeight={900} fontSize={30}>
                PICO {dados.pontos[iPico].rotulo} · {num(alto)}
              </text>
            </g>}
          </svg>
          <div style={{ ...label, display: 'flex', justifyContent: 'space-between' }}>
            <span>{dados.pontos[0].rotulo} · {num(valores[0])}</span>
            <span>{dados.pontos.at(-1)?.rotulo} · {num(valores[valores.length - 1])}</span>
          </div>
          <Fonte>{dados.fonte}</Fonte>
        </div>
      </>;
    }
    case 'barras': {
      const { zero, w } = larguras(dados.itens);
      return <>
        <Titulo {...dados} cor={C.azul} />
        <div style={{ ...box, marginTop: 20, padding: '20px 32px' }}>
          {dados.itens.map((item, i) => {
            const cor = cores[item.cor ?? (i === 0 ? 'cinza' : 'neutro')];
            // DESIGN.md regras 5 e 6: número de 150 px e espaços curtos, para 2 itens caberem sem encolher.
            return <div key={i} style={i === 0 ? undefined : { borderTop: `2px solid ${C.trilho}`, marginTop: 18, paddingTop: 14 }}>
              <div style={{ ...label, fontSize: 28, color: cor }}>{item.rotulo}</div>
              <Numero valor={item.numero} tamanho={150} cor={cor} margem="0 0 8px" />
              <Bar value={w[i]} zero={zero} color={cor} k={prog(t, inicio + 0.25 + 0.35 * i, 0.7)} />
            </div>;
          })}
          {zero === 50 && <div style={{ ...label, fontSize: 22, display: 'flex', justifyContent: 'space-between', marginTop: 12 }}><span>◀ CAIU</span><span>0</span><span>SUBIU ▶</span></div>}
          <div style={{ ...texto, fontWeight: 800, fontSize: 36, color: C.neutro, marginTop: 14 }}>{dados.nota}</div>
          <Fonte>{dados.fonte}</Fonte>
        </div>
      </>;
    }
    case 'mapa_regioes':
      return <>
        <Titulo {...dados} cor={C.azul} />
        <div style={{ ...box, marginTop: 32 }}><MapaBR altura={720} fracao={dados.regioes} rotuloMT={dados.mapa_mt} /><Fonte>{dados.fonte}</Fonte></div>
      </>;
    case 'cards':
      return <>
        <Titulo {...dados} cor={C.ouro} />
        {dados.itens.map((item, i) => {
          const cor = cores[item.cor ?? 'neutro'];
          // 2 preços: cada um aparece quando a voz diz. O 1º card já abre a cena, só com "R$", o rótulo e a fonte.
          const dito = item.numero && dados.itens.length > 1 ? prog(t, ditoEm(item.numero, palavras, inicio) - 0.25, 0.3) : 1;
          const entra = i > 0 ? dito : 1;
          return <div key={i} style={{ ...box, borderColor: dito < 0.5 ? C.borda : cor, marginTop: i === 0 ? 22 : 20, opacity: entra, transform: `translateY(${(1 - entra) * 30}px)` }}>
            {item.numero && <div style={{ position: 'relative', marginBottom: dados.itens.length > 1 ? 6 : 14 /* a vírgula desce além da linha */ }}>
              {dito < 1 && MOEDA.test(item.numero) && <div style={{ position: 'absolute', opacity: 1 - dito }}><Numero valor="R$" tamanho={164} cor={C.muted} /></div>}
              <div style={{ opacity: dito }}><Numero valor={item.numero} tamanho={dados.itens.length > 1 ? 164 : noCard(item.numero)} cor={cor} /></div>
            </div>}
            {item.rotulo && <div style={{ ...label, color: dito < 0.5 ? C.muted : cor, marginBottom: 8 }}>{item.rotulo}</div>}
            {item.percentual !== undefined && <div style={{ opacity: dito }}><Bar value={item.percentual} color={cor} /></div>}
            <div style={{ ...texto, marginTop: item.percentual !== undefined ? 26 : 0, fontSize: item.numero ? 34 : 48, fontWeight: 800, color: item.rotulo ? C.text : cor, opacity: dito }}>{item.titulo}</div>
            {item.texto && <div style={{ ...texto, fontSize: 35, fontWeight: 600, marginTop: 22 }}>{item.texto}</div>}
            {/* dois preços: cada card com a sua fonte; dois textos: uma fonte só, no fim */}
            {(item.numero || i === dados.itens.length - 1) && <Fonte>{dados.fonte}</Fonte>}
          </div>;
        })}
      </>;
    case 'checklist_acao':
      return <>
        <Titulo {...dados} cor={C.ouro} />
        <div style={{ ...box, ...texto, fontWeight: 800, fontSize: 46, borderColor: C.ouro, marginTop: 36 }}>{dados.destaque}</div>
        <div style={{ ...box, marginTop: 28 }}>
          <div style={{ ...label, color: C.ouro }}>O QUE CONFERIR</div>
          <div style={{ ...texto, fontSize: 43, fontWeight: 800, marginTop: 18 }}>{dados.acao}</div>
          <div style={{ ...texto, fontSize: 34, fontWeight: 600, color: C.neutro, marginTop: 26 }}>{dados.apoio}</div>
          <Fonte>{dados.fonte}</Fonte>
        </div>
      </>;
    case 'fecho_app':
      return <>
        <div style={{ display: 'flex', justifyContent: 'center', marginTop: 40 }}><LogoMarca size={170} k={clamp01(pop(t, inicio))} id="fecho" brilho={0.3} /></div>
        <div style={{ ...PLACA, marginTop: 42 }}>
          <div style={{ ...headline, textAlign: 'center', fontSize: 82 }}>PULSO <span style={{ color: C.greenLight }}>NEWS</span></div>
          <div style={{ fontFamily: FONT, fontSize: 34, fontWeight: 700, color: C.muted, textAlign: 'center', marginTop: 16 }}>DO PULSO DO CAMPO</div>
        </div>
        <div style={{ ...box, ...texto, marginTop: 46, borderColor: C.greenLight, textAlign: 'center', fontSize: 49, fontWeight: 800, lineHeight: 1.2 }}>{cta}<Fonte>{dados.fonte}</Fonte></div>
        {/* CTA como botão: entra com mola depois do texto e pulsa na batida da trilha */}
        <div style={{ display: 'flex', justifyContent: 'center', marginTop: 44 }}>
          <div style={{
            transform: `scale(${(0.6 + 0.4 * clamp01(pop(t, inicio + 0.6))) * (1 + 0.035 * Math.exp(-((Math.max(0, t - inicio) % BEAT) / BEAT) * 5))})`,
            opacity: clamp01(pop(t, inicio + 0.6) * 1.5),
            background: `linear-gradient(90deg, ${C.greenLight}, ${C.green})`, borderRadius: 999, padding: '26px 52px',
            boxShadow: '0 0 50px rgba(52,211,153,.45)', fontFamily: FONT, fontWeight: 900, fontSize: 40, letterSpacing: 1, color: C.bg, textAlign: 'center',
          }}>{dados.selo}</div>
        </div>
      </>;
  }
};

/** DESIGN.md regra 6: o conteúdo da cena acaba acima da faixa da legenda. Se passar, a cena inteira
 * encolhe (de cima para baixo) até caber; nunca invade a legenda nem é cortada. */
const Encaixe: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const ref = React.useRef<HTMLDivElement>(null);
  React.useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.transform = 'none';
    const k = Math.min(1, ALTURA_CENA / Math.max(1, el.scrollHeight));
    el.style.transform = `scale(${k})`;
  });
  // centrado na altura útil; 'safe' não deixa a cena que encolhe subir por cima do cabeçalho
  return (
    <div style={{ height: ALTURA_CENA, display: 'flex', flexDirection: 'column', justifyContent: 'safe center' }}>
      <div ref={ref} style={{ transformOrigin: '50% 0%' }}>{children}</div>
    </div>
  );
};

export const CenaBR: React.FC<{ dados: Cena; t: number; janela: Janela; primeira: boolean; cta: string; palavras: Palavra[] }> =
  ({ dados, t, janela, primeira, cta, palavras }) => (
    // DESIGN.md regra 7: a cena só entra quando a anterior já saiu (sai em [e-0,2; e], entra em [s; s+0,2]):
    // nunca dois conjuntos de números visíveis juntos.
    <Camada t={t} de={primeira ? -0.5 : janela.s} ate={janela.e + (dados.tipo === 'fecho_app' ? 0.2 : 0)}
      fin={0.2} fout={0.2} dy={primeira ? 0 : 24}>
      <div style={{ position: 'absolute', left: 58, right: 58, top: TOPO_CENA, color: C.text }}>
        <Encaixe>
          <Conteudo dados={dados} t={t} inicio={janela.s} cta={cta} palavras={palavras} />
        </Encaixe>
      </div>
    </Camada>
  );
