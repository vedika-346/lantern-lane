"use strict";
// All artwork is drawn here from simple shapes, so there are no image files.

const WOMEN = new Set(["Meera", "Asha", "Leela", "Tara", "Nisha", "Maya", "Zoya", "Ira", "Priya", "Savitri", "Dolly"]);
const SKIN = [["#d9a074", "#c4875a"], ["#b87b50", "#a0663f"], ["#e6b58c", "#d09a6f"], ["#96603c", "#7f4e2f"]];

// Each style: [behind the head, over the head]
const HAIR = {
  long: ["M31 58C28 24 44 14 60 14s32 10 29 44l3 40c-10 6-20 4-22-2H50c-4 6-14 7-22 2z", "M37 52c0-18 10-24 23-24s23 6 23 24c-6-3-9-9-11-14-9 5-22 6-30 4-2 4-3 7-5 10z"],
  bun: ["M60 2a13 13 0 1 1 0 26 13 13 0 0 1 0-26zM34 54c-2-24 12-34 26-34s28 10 26 34z", "M36 54c-1-20 10-28 24-28s25 8 24 28c-5-6-8-12-24-15-16 3-19 9-24 15z"],
  bob: ["M30 78c-3-44 10-61 30-61s33 17 30 61c-7 4-14 2-16-3H46c-2 5-9 7-16 3z", "M37 54c-2-20 9-29 23-29s25 9 23 29l-4-9H41z"],
  curls: ["M60 12c9-4 18 1 20 8 9 1 14 11 10 19 6 7 5 17-2 22 2 9-5 17-13 16H45c-8 1-15-7-13-16-7-5-8-15-2-22-4-8 1-18 10-19 2-7 11-12 20-8z", "M37 50c0-10 4-16 10-18 3-5 10-5 13-2 4-4 11-3 13 2 7 2 10 8 10 18-5-2-8-6-9-10-5 2-9 1-12-2-4 4-9 4-13 2-3 5-7 8-12 10z"],
  crop: ["", "M36 53c-4-24 8-36 24-36s28 12 24 36l-4-3c0-8-2-13-6-16-9 3-20 3-28 0-4 3-6 8-6 16z"],
  side: ["", "M36 54c-5-23 5-38 27-38 17 0 25 15 21 38l-4-3c0-9-1-14-5-18-11 0-21-2-29-8-4 6-6 14-6 26z"],
  wild: ["", "M35 55c-6-9-5-18 0-23 0-9 9-14 15-12 6-6 17-5 20 1 9 0 15 8 13 15 4 6 3 14 2 19l-5-4c0-7-1-11-5-14-9 3-21 3-29 0-5 3-7 9-7 14z"],
  thin: ["", "M36 58c-4-9-3-19 2-24 1 6 1 13 0 20zM84 58c4-9 3-19-2-24-1 6-1 13 0 20zM44 25c9-7 23-7 32 0-10-3-22-3-32 0z"],
};
const CLOTHES = {
  manager: ["#a80f63", '<path d="M50 104l10 14 10-14 6 4-16 26-16-26z" fill="#fbfdfc"/><path d="M60 118v32" stroke="#7d0a49" stroke-width="2"/>'],
  restorer: ["#4b6b7c", '<path d="M42 112h36v40H42z" fill="#d9b25a"/><path d="M44 112l4-9M76 112l-4-9" stroke="#d9b25a" stroke-width="5"/><path d="M51 130h18v10H51z" fill="#b98f38"/>'],
  researcher: ["#6d7f2f", '<path d="M42 100c10 10 26 10 36 0l3 9c-12 11-30 11-42 0z" fill="#e8d9a0"/><path d="M69 110l8 28-10 2-5-28z" fill="#e8d9a0"/>'],
  archivist: ["#7a5230", '<path d="M50 103l10 20 10-20z" fill="#dcecee"/><path d="M60 123v28" stroke="#5b3b20" stroke-width="2"/><g fill="#e8d9a0"><circle cx="64" cy="131" r="2"/><circle cx="64" cy="142" r="2"/></g>'],
  assistant: ["#2f7d86", '<path d="M44 106l22 34M76 106l-14 22" stroke="#f1e3ae" stroke-width="4"/><rect x="58" y="134" width="17" height="13" rx="2" fill="#fbfdfc"/>'],
  clerk: ["#e7ecef", '<path d="M50 103l10 9 10-9 4 5-14 11-14-11z" fill="#c7d3d9"/><path d="M56 113h8l4 28-8 9-8-9z" fill="#a80f63"/>'],
  witness: ["#c9772e", '<path d="M38 108c14 14 30 14 44 0l12 10c-20 18-48 18-68 0z" fill="#8c3f2b"/>'],
};
const FACE = {
  calm: { brow: "M44 47q6-4 11-1M65 46q5-3 11 1", mouth: "M52 77q8 4 16 0", extra: "" },
  rattled: { brow: "M44 47q6-6 11-6M65 41q5 0 11 6", mouth: "M53 78q4-3 7 0t7 0", extra: '<path class="sweat" d="M84 44c4 6 4 10 0 10s-4-4 0-10z" fill="#bfe3ee"/>' },
  cornered: { brow: "M43 42l12 5M65 47l12-5", mouth: "M52 80q8-7 16 0", extra: '<path class="sweat" d="M84 42c4 6 4 10 0 10s-4-4 0-10z" fill="#bfe3ee"/><path class="sweat late" d="M35 48c4 6 4 10 0 10s-4-4 0-10z" fill="#bfe3ee"/>' },
};

function hash(text) {
  let h = 7;
  for (const c of text) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return h;
}

function look(person, index) {
  const h = hash(person.name), woman = WOMEN.has(person.name.split(" ")[0]);
  const styles = woman ? ["long", "curls", "bob", "bun"] : ["crop", "wild", "side", "thin"];
  return { // offsetting by position keeps everyone in a case distinct
    hair: person.witness ? (woman ? "bun" : "thin") : styles[index % 4],
    skin: SKIN[(h + index) % 4],
    tint: person.witness ? "#c9ced2" : ["#1c2530", "#3a2418", "#26201f"][(h >>> 3) % 3],
    glasses: /archivist|clerk|guard|vendor/.test(person.role),
    beard: !woman && (index % 2 === 1 || person.witness),
    clothes: person.witness ? CLOTHES.witness : CLOTHES[person.role.split(" ").pop()] || CLOTHES.manager,
  };
}

function portrait(person, index, mood = "calm") {
  const l = look(person, index), f = FACE[mood], [skin, shade] = l.skin, [cloth, detail] = l.clothes;
  return `<svg viewBox="0 0 120 150" aria-hidden="true">
    ${HAIR[l.hair][0] ? `<path d="${HAIR[l.hair][0]}" fill="${l.tint}"/>` : ""}
    <path d="M8 152c2-32 20-42 40-46h24c20 4 38 14 40 46z" fill="${cloth}"/>
    <path d="M50 82h20v22c-5 9-15 9-20 0z" fill="${shade}"/>${detail}
    <circle cx="36" cy="60" r="6" fill="${shade}"/><circle cx="84" cy="60" r="6" fill="${shade}"/>
    <path d="M37 50c0-18 10-26 23-26s23 8 23 26c0 26-10 42-23 42S37 76 37 50z" fill="${skin}"/>
    ${l.beard ? `<path d="M38 62c2 24 11 34 22 34s20-10 22-34c-4 8-8 9-12 8-6-3-14-3-20 0-4 1-8 0-12-8z" fill="${l.tint}"/>` : ""}
    <path d="M60 56l-3 12h6" fill="none" stroke="${shade}" stroke-width="2.500" stroke-linecap="round" stroke-linejoin="round"/>
    <g class="eyes"><ellipse cx="50" cy="56" rx="5" ry="${mood === "calm" ? 3.6 : 4.6}" fill="#fff"/><ellipse cx="70" cy="56" rx="5" ry="${mood === "calm" ? 3.6 : 4.6}" fill="#fff"/><circle cx="${mood === "calm" ? 50 : 52}" cy="56" r="2.600" fill="#1c2530"/><circle cx="${mood === "calm" ? 70 : 72}" cy="56" r="2.600" fill="#1c2530"/></g>
    <path d="${f.brow}" fill="none" stroke="${l.tint === "#c9ced2" ? "#8d959b" : l.tint}" stroke-width="3" stroke-linecap="round"/>
    <path d="${f.mouth}" fill="none" stroke="${l.beard ? "#e9b3a0" : "#6e2f2a"}" stroke-width="2.800" stroke-linecap="round"/>
    ${HAIR[l.hair][0] ? `<path d="M36 52C35 31 46 22 60 22s25 9 24 30c-4-11-12-18-24-18s-20 7-24 18z" fill="${l.tint}"/>` : ""}<path d="${HAIR[l.hair][1]}" fill="${l.tint}"/>
    ${l.glasses ? '<g fill="none" stroke="#1c2530" stroke-width="2"><circle cx="50" cy="56" r="9"/><circle cx="70" cy="56" r="9"/><path d="M59 55h2M41 54l-5-2M79 54l5-2"/></g>' : ""}
    ${f.extra}</svg>`;
}

// The street outside. Windows and lamp go dark once the player finds the power cut notice.
function street() {
  const blocks = [[0, 150, 92], [92, 118, 80], [172, 168, 110], [282, 128, 84], [366, 104, 120], [486, 146, 96], [582, 112, 88], [670, 158, 104], [774, 122, 96], [870, 186, 112], [1282, 176, 108], [1390, 134, 96], [1486, 196, 114]];
  let out = "";
  blocks.forEach(([x, h, w], i) => {
    const top = 262 - h, fill = i % 2 ? "#21455f" : "#1d3e57";
    out += i % 3 === 1 ? `<path d="M${x} ${top}l${w / 2}-26 ${w / 2} 26v${h}H${x}z" fill="${fill}"/>` : `<path d="M${x} ${top}h${w}v${h}H${x}z" fill="${fill}"/>`;
    for (let r = 0; r * 34 < h - 42; r++) for (let c = 0; c * 25 < w - 28; c++) {
      if ((i * 7 + r * 5 + c * 3) % 4 < 2) out += `<rect class="lit" x="${x + 14 + c * 25}" y="${top + 16 + r * 34}" width="11" height="17" fill="#f1d583"/>`;
      else out += `<rect x="${x + 14 + c * 25}" y="${top + 16 + r * 34}" width="11" height="17" fill="#16324a"/>`;
    }
  });
  let rain = "";
  for (let i = 0; i < 90; i++) { const x = (i * 197) % 1640, y = (i * 83) % 300; rain += `M${x} ${y}l-5 17`; }
  return `<svg viewBox="0 0 1600 320" preserveAspectRatio="xMaxYMax slice">
    <rect width="1600" height="320" fill="#16324a"/><circle cx="1240" cy="58" r="26" fill="#f1e3ae" opacity=".9"/><circle cx="1250" cy="51" r="23" fill="#16324a"/>
    ${out}
    <g><path d="M1000 96h264v166h-264z" fill="#35586b"/><path d="M990 84h284v14H990z" fill="#a80f63"/>
      <g fill="#16324a"><rect x="1030" y="112" width="34" height="28"/><rect x="1115" y="112" width="34" height="28"/><rect x="1200" y="112" width="34" height="28"/></g>
      <rect class="lit" x="1115" y="112" width="34" height="28" fill="#f1d583"/>
      <rect x="1000" y="148" width="264" height="24" fill="#f1e3ae"/><text id="sign" x="1132" y="165" text-anchor="middle" font-family="Alegreya, serif" font-weight="700" fill="#16324a"></text>
      <rect x="1014" y="182" width="86" height="58" fill="#16324a"/><rect class="lit" x="1014" y="182" width="86" height="58" fill="#f6df97"/>
      <g fill="#a80f63"><rect x="1022" y="216" width="8" height="24"/><rect x="1047" y="219" width="7" height="21"/></g><g fill="#2f7d86"><rect x="1032" y="211" width="6" height="29"/><rect x="1056" y="214" width="9" height="26"/></g><g fill="#7a5230"><rect x="1040" y="214" width="6" height="26"/><path d="M1072 240l6-24 8 2-6 24z"/></g>
      <rect x="1114" y="182" width="42" height="80" fill="#16324a"/><circle cx="1149" cy="224" r="2.500" fill="#f1e3ae"/>
      <rect x="1170" y="182" width="80" height="58" fill="#16324a"/><rect class="lit" x="1170" y="182" width="80" height="58" fill="#f6df97"/><rect x="1186" y="196" width="48" height="32" fill="#8fbfca" stroke="#7a5230" stroke-width="3"/><path d="M1188 216c14-14 28 8 44-8" fill="none" stroke="#fbfdfc" stroke-width="4"/>
      <path d="M1006 172h252l12 14H994z" fill="#7d0a49"/></g>
    <g><path class="lit" d="M944 152l-54 110h108z" fill="#f6df97" opacity=".22"/><path d="M944 150v112M944 146h-12M944 146h12" stroke="#0f2536" stroke-width="5"/><path d="M935 128h18l4 20h-26z" fill="#0f2536"/><path class="lit" d="M938 132h12l3 13h-18z" fill="#f9e7a8"/></g>
    <rect y="260" width="1600" height="8" fill="#0f2536"/><rect y="268" width="1600" height="52" fill="#3f7f90"/>
    <path d="M0 284h180M260 296h220M560 282h140M820 300h260M1010 284h230M1300 294h180M80 310h160M1180 311h200M640 312h120" stroke="#8fbfca" stroke-width="2.500"/>
    <path class="lit" d="M1020 272h76l-10 30h-60zM1174 272h72l-8 30h-54zM938 272h14v40h-14z" fill="#f1d583" opacity=".4"/>
    <path class="rain" d="${rain}" stroke="#b9d6df" stroke-width="1.300" opacity=".35"/></svg>`;
}
