// The cast, drawn and moved by animeStudio (github.com/denerFernandes/animeStudio, MIT): skeletons with hands, clips, fifteen
// feelings and lips that follow the letters. Here a scene of FRIDAY's script becomes one of its scenes; places, camera, captions
// and sound stay ours. Every frame is worked out from the time alone, so frames can be drawn in any order.
import React from 'react';
import {compileScene, cuesFromText, evaluateScene, nodeToString, prefixFrame} from '@anime-studio/core';
import {animalCharacter, animalInfo, birdCharacter, blobCharacter, cartoonAnatomy, cartoonCharacter, cartoonInfo, critterInfo, livingPropCharacter, styledAnatomy} from '@anime-studio/kit';

const kid = {build: 'child', skin: '#f0bd94', bottom: 'shorts', bottomColor: '#3c4a78', shoes: 'sneakers', shoeColor: '#f4f1ea'};
const grown = {build: 'man', skin: '#f0c39c', bottom: 'pants', bottomColor: '#39415e', shoes: 'dress', shoeColor: '#3a2a22'};
// kind: [maker, what it looks like, how tall it stands beside the others (a kid = 1)]
const KIND = {
  girl: ['human', {...kid, female: true, hair: 'ponytail', hairColor: '#6b3f26', top: 'tee', color: '#ff7f9f', accent: '#ffd44f'}, 1],
  boy: ['human', {...kid, hair: 'sidePart', hairColor: '#2f2622', top: 'stripes', color: '#4f9be8', top2: '#ffffff'}, 1],
  baby: ['human', {...kid, build: 'baby', hair: 'tuft', hairColor: '#8a5a34', top: 'overalls', color: '#ffd27a'}, 0.62],
  woman: ['human', {...grown, build: 'woman', female: true, hair: 'bob', hairColor: '#4a2b1c', top: 'cardigan', color: '#ffffff', top2: '#3f8f7d'}, 1.16],
  man: ['human', {...grown, hair: 'sidePart', hairColor: '#3a2820', top: 'shirt', color: '#5b8fd0'}, 1.22],
  person: ['human', {...grown, hair: 'sidePart', hairColor: '#3a2820', top: 'shirt', color: '#3f8f7d'}, 1.18],
  grandpa: ['human', {...grown, build: 'elder', hair: 'receding', hairColor: '#eceaf2', top: 'cardigan', color: '#ffffff', top2: '#6d8f6a', glasses: true, moustache: true, wrinkles: true}, 1.08],
  grandma: ['human', {...grown, build: 'elder', female: true, hair: 'bun', hairColor: '#eceaf2', top: 'cardigan', color: '#ffffff', top2: '#8a5fb0', bottom: 'longSkirt', bottomColor: '#4f4a78', glasses: true, wrinkles: true}, 1.04],
  fox: ['animal', {species: 'fox', color: '#f2803a', color2: '#fff1dd'}, 0.72], cat: ['animal', {species: 'cat', color: '#8d9bb8', color2: '#eef2fb'}, 0.68],
  dog: ['animal', {species: 'dog', color: '#c98f55', color2: '#fbead2', collar: '#d94f3d'}, 0.76], bear: ['animal', {species: 'bear', color: '#9a6a48', color2: '#e9c9a4'}, 0.95],
  rabbit: ['animal', {species: 'rabbit', color: '#d9cbb8', color2: '#ffffff'}, 0.72], dragon: ['animal', {species: 'dragon', color: '#4fb37a', color2: '#f7e7a1', wings: true}, 1],
  horse: ['animal', {species: 'horse', color: '#a8683c', color2: '#f3dfc4'}, 1.2], sheep: ['animal', {species: 'sheep', color: '#fbf6ea', color2: '#5a4a44'}, 0.76],
  mouse: ['animal', {species: 'mouse', color: '#a9a6b8', color2: '#f2eef8'}, 0.5], pig: ['animal', {species: 'hog', color: '#f0a3a8', color2: '#f8c8c8'}, 0.72],
  owl: ['bird', {kind: 'owl', color: '#7f6bb0', color2: '#e8defa', beak: '#ffb545'}, 0.72], bird: ['bird', {kind: 'songbird', color: '#4f8fd8', color2: '#eaf4ff', crest: true}, 0.52],
  duck: ['bird', {kind: 'duck', color: '#fdf6e3', beak: '#ffa03a'}, 0.6], chicken: ['bird', {kind: 'chicken', color: '#f7efe2', comb: '#e2483d'}, 0.62],
  monster: ['blob', {color: '#8d6fd8', color2: '#d9ccf7', horns: '#ffd27a'}, 0.8], alien: ['blob', {color: '#6fce7a', color2: '#d9f7c4', cyclops: true, antennae: true}, 0.76],
  robot: ['blob', {color: '#7fb4c9', color2: '#dff4fb', robot: true}, 0.8],
  teapot: ['prop', {kind: 'teapot', color: '#e07a5f', steam: true}, 0.66], mug: ['prop', {kind: 'mug', color: '#ffc93c', steam: true}, 0.6], lamp: ['prop', {kind: 'lamp', color: '#4f9be8'}, 0.76], box: ['prop', {kind: 'box', color: '#c99a62'}, 0.66],
};
export const isToon = (kind) => kind in KIND;

const HAIR = {long: 'long', short: 'sidePart', curly: 'afro', bald: 'bald', sides: 'receding'};
const HAT = {cap: 'cap', straw: 'cowboy', helmet: 'top', crown: undefined};
const made = new Map();
// The finished character and its height, made once: {doc, tall}
const character = (a) => {
  const key = JSON.stringify([a.kind, a.color, a.outfit, a.person]);
  if (made.has(key)) return made.get(key);
  const [maker, base] = KIND[a.kind];
  const {color, ...rest} = base, mine = a.color || color, name = 'c';
  let doc, tall;
  if (maker === 'human') {
    const p = a.person, two = rest.top === 'cardigan';           // there top2 is the jacket
    const who = {name, ...rest, topColor: two ? color : mine, ...(two && a.color ? {top2: a.color} : {}),
      ...(p ? {skin: p.skin || rest.skin, hair: HAIR[p.hair] || rest.hair, hairColor: p.hairColor || rest.hairColor, glasses: Boolean(p.glasses), goatee: Boolean(p.beard), moustache: Boolean(p.beard), stubble: Boolean(p.beard), hat: HAT[p.hat]} : {}), ...(a.outfit || {})};
    if (a.outfit?.top && ['cardigan', 'jacket', 'blazer'].includes(who.top)) Object.assign(who, {topColor: a.outfit.top2 || '#ffffff', top2: mine});
    else if (a.outfit?.top) who.topColor = mine;
    const body = structuredClone(styledAnatomy(cartoonAnatomy(who), 'cartoon', who));
    body.body.head *= who.build === 'baby' ? 1 : 1.1;              // a little more head: friendlier, and the face reads on a phone
    doc = cartoonCharacter(who, {style: 'cartoon', anatomy: body});
    tall = cartoonInfo(doc, who).height;
  } else {
    doc = {animal: animalCharacter, bird: birdCharacter, blob: blobCharacter, prop: livingPropCharacter}[maker]({name, ...(maker === 'animal' ? {build: 'chunky', legs: 0.82, eyes: 1.25} : maker === 'bird' ? {eyes: 1.15} : {}), ...rest, color: mine});
    tall = (maker === 'animal' ? animalInfo : critterInfo)(doc).height;
  }
  const out = {doc, tall, maker};
  made.set(key, out);
  return out;
};

// what a word of the script is called by each body; the first one it can do is taken
const ACT = {
  wave: ['wave', 'paw', 'beg'], point: ['point', 'paw', 'flap', 'talk'], present: ['present', 'point', 'bow', 'wave', 'beg'], dance: ['groove', 'dance', 'bounce', 'hop', 'wag', 'flap'], think: ['think', 'sniff', 'bob', 'squish', 'rattle'],
  cheer: ['cheer', 'jump'], jump: ['jump', 'hop'], shrug: ['shrug', 'shake', 'bob'], laugh: ['laugh', 'bounce', 'pant', 'rattle', 'bob'], clap: ['clap', 'cheer', 'wag', 'flap'], cry: ['cry', 'shake', 'howl', 'bob'],
  idea: ['pointUp', 'jump', 'wave'], scared: ['scared', 'shake'], read: ['read', 'nod', 'bob', 'talk'], sit: ['sit', 'squish'], sleep: ['sleep', 'lie'],
};
const ONCE = new Set(['shrug', 'jump', 'bow', 'sniff', 'beg', 'paw', 'peck', 'point_']);
const FEEL = {normal: ['neutral'], happy: ['happy'], sad: ['sad'], surprised: ['surprised'], angry: ['angry'], sleepy: ['annoyed', 'neutral'], scared: ['scared'], excited: ['excited'], laughing: ['joy'], crying: ['crying', 'sad'], smug: ['smug'], curious: ['curious', 'surprised'], proud: ['happy']};
const SIGN = {surprised: 'surprise', scared: 'sweat', angry: 'anger', crying: 'gloom', curious: 'question', excited: 'sparkle'};   // a small sign beside the head
export const HOP = 0.8;                                                                                                       // one jump, seconds (core/youtube_film.py: HOP)
const pick = (list, has) => list.find((x) => has && x in has);

// One scene of the script → a scene of animeStudio. unit: pixels of a kid's height.
const build = (sc, w, h, ground, unit) => {
  const actors = [], script = [], characters = {}, first = {};
  const cast = sc.actors.filter((a) => isToon(a.kind));
  const place = (i) => ground + (h > w ? 46 : 54) + (i % 2) * 20;
  cast.forEach((a, i) => {
    const {doc, tall, maker} = character(a), clips = doc.clips, me = a.id;
    const scale = (unit * KIND[a.kind][2] * (a.size || 1)) / tall, x = a.x * w, say = (at, action, more) => script.push({at: Math.max(0, at), actor: me, action, ...more});
    characters[me] = doc;
    const others = cast.filter((b) => b.id !== me);
    const left = others.length ? others.reduce((n, b) => n + (b.x - a.x), 0) < 0 : Boolean(a.flip);
    const goes = a.enter ? (a.x < 0.5 ? 1 : -1) : ['walk', 'run'].includes(a.act) ? (a.flip ? -1 : 1) : 0;
    const gait = a.enter ? pick(['run', 'hop', 'walk'], clips) : pick(a.act === 'run' ? ['run', 'hop'] : ['walk', 'hop'], clips);
    const speed = gait ? ((clips[gait].stride || 120) * scale) / clips[gait].duration : 200;
    const trip = !goes ? 0 : a.enter ? Math.abs((goes > 0 ? -0.16 : 1.16) * w - x) : Math.min(speed * Math.min(sc.dur, 4), w * 0.3);
    const time = trip ? Math.min(sc.dur, Math.max(0.7, trip / speed)) : 0;
    actors.push({id: me, character: me, x: a.enter ? x - goes * trip : trip ? x - goes * trip / 2 : x, y: place(i), scale, flip: (goes || (left ? -1 : 1)) < 0});
    first[me] = {time};
    say(0, 'play', {clip: 'idle', loop: true, layer: -1, fadeIn: 0});
    const views = doc.controls.view?.poses, still = maker === 'animal' ? 'half' : others.length ? 'q24' : 'half';
    if (views) say(0, 'pose', {control: 'view', value: trip ? 'profile' : still in views ? still : 'profile', duration: 0});
    if (trip) {
      say(0, 'walkTo', {x: a.enter ? x : x + goes * trip / 2, duration: time, clip: gait, ease: 'linear'});
      if (views) say(time, 'pose', {control: 'view', value: still in views ? still : 'profile', duration: 0.2});
      if (goes < 0 !== left && others.length) say(time, 'face', {direction: left ? 'left' : 'right'});
    }
    const feels = doc.controls.emotion?.poses;
    const feel = (at, mood, long = 0.25) => { const v = pick(FEEL[mood] || FEEL.normal, feels); if (v) say(at, 'pose', {control: 'emotion', value: v, duration: long}); };
    feel(0, a.mood, 0);
    const act = (at, name, long, layer = 0) => {
      const clip = pick(ACT[name] || [], clips);
      if (!clip || long < 0.25) return;
      if (name === 'jump') for (let k = 0; k * HOP < long - 0.2 && k < 4; k++) say(at + k * HOP, 'play', {clip, speed: clips[clip].duration / HOP, duration: HOP, fadeIn: 0.06, fadeOut: 0.06, layer});
      else say(at, 'play', {clip, loop: !ONCE.has(clip), duration: Math.min(long, ONCE.has(clip) ? clips[clip].duration : long), fadeIn: 0.18, fadeOut: 0.22, layer});
    };
    if (a.act === 'sleep') { const v = pick(['sleep'], feels); if (v) say(0, 'pose', {control: 'emotion', value: v, duration: 0}); say(0.3, 'fx', {type: 'zzz', duration: Math.max(0.5, sc.dur - 0.4), scale: 1.4}); }
    if (!trip && a.act !== 'idle') act(0, a.act, sc.dur);
    sc.lines.forEach((l) => {
      if (l.who !== me) return;
      const cues = cuesFromText(l.text, {start: 0, duration: l.dur}).map((c) => {        // the letters say which mouth, the real voice says when it is shut
        const v = Number(l.env?.[Math.floor(((c.start + c.end) / 2) * 15)]);
        return v < 1 ? {...c, value: 'X'} : c;
      });
      say(l.from, 'say', {cues});
      if (l.mood) { feel(l.from - 0.1, l.mood); if (SIGN[l.mood]) say(l.from, 'fx', {type: SIGN[l.mood], scale: 1.5}); }
      if (l.act === 'idea') say(l.from, 'fx', {type: 'lightbulb', scale: 1.6, offset: [0, -45]});
      if (l.act === 'dance') say(l.from, 'fx', {type: 'notes', scale: 1.4});
      if (l.from + 0.1 < time && !l.act) return;                                          // still on the way
      if (l.act) act(Math.max(l.from, a.enter ? time : 0), l.act, l.act === 'jump' ? Math.max(l.dur, HOP) : l.dur + 0.15, 1); else if ('talk' in clips && a.act !== 'sleep') say(l.from, 'play', {clip: 'talk', loop: true, duration: l.dur, weight: 0.8});
    });
    if (doc.controls.look) {                                                              // who listens looks at who speaks; who speaks looks at who listens
      let last;
      [{who: null, from: 0}, ...sc.lines].forEach((l) => {
        const to = l.who === me || !cast.some((b) => b.id === l.who) ? (l.who === me ? others[0]?.id : undefined) : l.who;
        if (to && to !== last) { say(l.from, 'lookAt', {target: to}); last = to; }
      });
    }
  });
  script.sort((p, q) => p.at - q.at);
  const doc = {format: 'toon-scene', version: 1, width: w, height: h, fps: 30, duration: Math.max(0.5, sc.dur + 0.2), characters: Object.fromEntries(cast.map((a) => [a.id, `${a.id}.json`])), actors, script};
  return compileScene(doc, {characters});
};

const scenes = new WeakMap();
export const Cast = ({sc, s, w, h, ground, unit, tag}) => {
  let c = scenes.get(sc);
  if (!c) { c = build(sc, w, h, ground, unit); scenes.set(sc, c); }
  const f = prefixFrame(evaluateScene(c, Math.max(0, Math.min(sc.dur, s))), `${tag}-`);
  return <g dangerouslySetInnerHTML={{__html: (f.defs ? `<defs>${f.defs}</defs>` : '') + f.nodes.map(nodeToString).join('')}} />;
};
export const height = (a, unit) => unit * (KIND[a.kind]?.[2] || 0.92) * (a.size || 1);
