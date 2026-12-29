// FRIDAY Video Stüdyosu: bundle + render one MP4. Prints one JSON object per line:
// --cover=file.jpg also draws the film's cover picture (Film.jsx: Cover).
// {"stage":"bundle"} {"stage":"render","progress":0.42} {"done":"out.mp4"} or {"error":"..."}
import {bundle} from '@remotion/bundler';
import {renderMedia, renderStill, selectComposition} from '@remotion/renderer';
import path from 'node:path';
import fs from 'node:fs';

const out = (o) => process.stdout.write(JSON.stringify(o) + '\n');
const args = Object.fromEntries(process.argv.slice(2).map((a) => a.split(/=(.*)/s).slice(0, 2)).map(([k, v]) => [k.replace(/^--/, ''), v]));
try {
  const props = JSON.parse(fs.readFileSync(args.props, 'utf8'));
  out({stage: 'bundle'});
  const serveUrl = await bundle({entryPoint: path.resolve('src/index.jsx'), onProgress: () => {}});
  const browserExecutable = args.browser || null;
  if (args.sheet) {                                        // only the new drawings, side by side
    const still = await selectComposition({serveUrl, id: 'Sheet', inputProps: props, browserExecutable});
    await renderStill({composition: still, serveUrl, output: args.sheet, inputProps: props, browserExecutable, imageFormat: 'png'});
    out({done: args.sheet});
    process.exit(0);
  }
  if (args.brand) {                                        // a channel's pictures: the round one and the wide one
    for (const [id, file] of [['Round', args.brand], ['Wide', args.brand.replace(/profil\.png$/, 'banner.png')]]) {
      const still = await selectComposition({serveUrl, id, inputProps: props, browserExecutable});
      await renderStill({composition: still, serveUrl, output: file, inputProps: props, browserExecutable, imageFormat: 'png'});
    }
    out({done: args.brand});
    process.exit(0);
  }
  if (args.still) {                                        // only the cover, for a film that is already there
    const still = await selectComposition({serveUrl, id: 'Cover', inputProps: props, browserExecutable});
    await renderStill({composition: still, serveUrl, output: args.still, inputProps: props, browserExecutable, imageFormat: 'jpeg', jpegQuality: 90});
    out({done: args.still});
    process.exit(0);
  }
  const composition = await selectComposition({serveUrl, id: 'Main', inputProps: props, browserExecutable});
  out({stage: 'render', frames: composition.durationInFrames});
  let last = -1;
  await renderMedia({
    composition, serveUrl, codec: 'h264', outputLocation: args.out, inputProps: props,
    browserExecutable, concurrency: args.concurrency ? Number(args.concurrency) : null,
    onProgress: ({progress}) => { const p = Math.floor(progress * 20) / 20; if (p !== last) { last = p; out({stage: 'render', progress: p}); } },
  });
  if (args.cover) {
    const still = await selectComposition({serveUrl, id: 'Cover', inputProps: props, browserExecutable});
    await renderStill({composition: still, serveUrl, output: args.cover, inputProps: props, browserExecutable, imageFormat: 'jpeg', jpegQuality: 90});
  }
  out({done: args.out});
} catch (e) {
  out({error: String(e && e.stack || e).slice(0, 1500)});
  process.exit(1);
}
