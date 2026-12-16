// node video/testes/medir.mjs <pedido.json>: renderiza os quadros pedidos, com e sem letras, e grava medidas.json.
// Pedido: { props, public, saida, quadros: [n] }. Quem chama e confere é testes/visual.py.
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { bundle } from '@remotion/bundler';
import { openBrowser, renderStill, selectComposition } from '@remotion/renderer';

const { props, public: publicDir, saida, quadros } = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const serveUrl = await bundle({ entryPoint: join(dirname(fileURLToPath(import.meta.url)), 'medida.tsx'), publicDir });
const browserExecutable = process.env.PULSO_CHROME || undefined;
const navegador = await openBrowser('chrome', { browserExecutable });
const medidas = {};
try {
  for (const semTexto of [false, true]) {
    const inputProps = { ...props, semTexto };
    const composition = await selectComposition({ serveUrl, id: 'Medida', inputProps, puppeteerInstance: navegador, browserExecutable });
    for (const frame of quadros) {
      await renderStill({
        composition, serveUrl, frame, inputProps, puppeteerInstance: navegador, browserExecutable,
        output: join(saida, `${semTexto ? 'fundo' : 'quadro'}-${frame}.png`),
        onBrowserLog: ({ text }) => {
          if (!text.startsWith('MEDIDA ')) return;
          const medida = JSON.parse(text.slice(7));
          medidas[medida.quadro] = medida;
        },
      });
    }
  }
} finally {
  await navegador.close({ silent: true });
}
writeFileSync(join(saida, 'medidas.json'), JSON.stringify(medidas));
