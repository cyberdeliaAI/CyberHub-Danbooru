// Run: node --test tests/danbooru.test.cjs
// Loads the DOM-free DanbooruCore script from the module page and checks the
// tag database, search, prompt parsing and formatting rules.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../modules/danbooru/__init__.py'), 'utf8');
const page = source.split('PAGE_BODY = r"""')[1].split('"""')[0];
const scripts = [...page.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);

function loadCore() {
    const ctx = vm.createContext({});
    vm.runInContext(scripts[0], ctx, {filename: 'danbooru-core.js'});
    return ctx.DanbooruCore;
}
const C = loadCore();
const CSV = [
    'solo,0,9223141,"alone,female_solo"',
    '1girl,0,7641780,"1girls,sole_female"',
    'highres,5,7237856,"high_res,hires"',
    'blue_eyes,0,3000000,blue_eye',
    'long_hair,0,5988783,longhair',
    'smile,0,5000000,smiling',
    'cat_ears,0,900000,nekomimi',
    'cat,0,400000,kitty',
    'hatsune_miku,4,150000,miku',
    'artoria_pendragon_(fate),4,60000,"saber_(fate),artoria"',
    'fate_(series),3,300000,fate',
    'vocaloid,3,200000,',
    'wlop,1,2000,',
    ':),0,90000,',
    '^_^,0,40000,',
    '0_0,0,30000,',
    'rare_obscure_tag,0,12,',
    'hair_ornament,0,500,',
].join('\n');
const db = C.parseCsv(CSV, 'fixture.csv');
const plain = obj => JSON.parse(JSON.stringify(obj));

test('both page scripts compile', () => {
    assert.equal(scripts.length, 2);
    for (const s of scripts) new vm.Script(s);
});

test('CSV formats load with categories, counts and aliases', () => {
    assert.equal(db.loaded, true);
    assert.equal(db.map['artoria_pendragon_(fate)'].cat, 4);
    assert.deepEqual(plain(db.map['1girl'].aliases), ['1girls', 'sole_female']);
    assert.equal(db.items[0].tag, 'solo', 'sorted by post count');
    assert.ok(db.map.masterpiece.synthetic, 'quality tags are added when missing');
    assert.equal(C.parseCsv('tag,count\nfoo,10\nbar,20', 'x').items.find(i => i.tag === 'bar').freq, 20);
    assert.equal(C.parseCsv('1|foo|0|33', 'x').map.foo.freq, 33);
    assert.equal(C.parseCsv('1\tbar\t0\t44', 'x').map.bar.freq, 44);
    assert.throws(() => C.parseCsv('# only a comment\n', 'x'), /empty/);
    assert.throws(() => C.parseCsv('tag\n', 'x'), /No tags/);
});

test('lookup prefers a real tag over an alias and resolves aliases', () => {
    assert.equal(C.lookup(db, '1girls').tag, '1girl');
    assert.equal(C.lookup(db, 'Blue Eyes').tag, 'blue_eyes');
    assert.equal(C.lookup(db, 'artoria_pendragon_\\(fate\\)').tag, 'artoria_pendragon_(fate)');
    assert.equal(C.lookup(db, 'cat').tag, 'cat');
    assert.equal(C.lookup(db, 'nothing_here'), null);
});

test('search ranks exact, alias, prefix and word matches first', () => {
    const tags = q => plain(C.search(db, q, {limit: 10}).results.map(r => r.item.tag));
    assert.deepEqual(tags('cat'), ['cat', 'cat_ears']);
    assert.equal(tags('miku')[0], 'hatsune_miku', 'alias exact match');
    assert.equal(C.search(db, 'miku', {}).results[0].via, 'miku');
    assert.deepEqual(tags('eyes'), ['blue_eyes']);
    assert.equal(tags('blue eyes')[0], 'blue_eyes', 'spaces match underscores');
    assert.deepEqual(tags('hair'), ['long_hair', 'hair_ornament'], 'tag and word starts rank together by post count');
    assert.deepEqual(tags('air'), ['long_hair', 'hair_ornament'], 'substring matches still appear');
    const exact = C.search(db, 'kitty', {exact: true});
    assert.equal(exact.results[0].item.tag, 'cat');
    assert.equal(C.search(db, 'a', {limit: 2}).results.length, 2);
    assert.ok(C.search(db, 'a', {limit: 2}).total > 2, 'total counts every match');
    assert.deepEqual(plain(C.search(db, '', {sort: 'alpha', limit: 3}).results.map(r => r.item.tag)), plain(db.items.map(i => i.low)).sort().slice(0, 3));
});

test('peel separates weights, emphasis and escaped parentheses', () => {
    assert.deepEqual(plain(C.peel('(blue eyes:1.2)')), {prefix: '(', core: 'blue eyes', suffix: ':1.2)', weight: 1.2});
    assert.deepEqual(plain(C.peel('((smile))')), {prefix: '((', core: 'smile', suffix: '))', weight: null});
    assert.equal(C.peel('artoria_pendragon_\\(fate\\)').core, 'artoria_pendragon_\\(fate\\)');
    assert.equal(C.peel('artoria_pendragon_(fate)').core, 'artoria_pendragon_(fate)');
    assert.deepEqual(plain(C.peel('(artoria_pendragon_\\(fate\\):1.1)')), {prefix: '(', core: 'artoria_pendragon_\\(fate\\)', suffix: ':1.1)', weight: 1.1});
    assert.equal(C.peel('(blue eyes').prefix, '(');
    assert.deepEqual(plain(C.peel('long hair:0.9)')), {prefix: '', core: 'long hair', suffix: ':0.9)', weight: 0.9});
    assert.equal(C.peel('[smile]').core, 'smile');
    assert.equal(C.peel('tag:1.2').core, 'tag:1.2', 'a weight outside parentheses is not syntax');
    assert.equal(C.peel(':)').core, ':)', 'emoticons are not unbalanced syntax');
    assert.equal(C.peel(';)').core, ';)');
    assert.equal(C.parseChunk(')', null).kind, 'syntax');
});

test('prompt analysis keeps LoRA, BREAK and emoticons and finds duplicates', () => {
    const a = C.analyzePrompt('(blue eyes:1.2), artoria_pendragon_\\(fate\\), ((smile)), <lora:foo:0.8>, BREAK, 1girl, 1girls, :), ^_^, bleu_eyes, rare_obscure_tag', db);
    assert.deepEqual(plain(a.known.map(t => t.item.tag)), ['blue_eyes', 'artoria_pendragon_(fate)', 'smile', '1girl', '1girl', ':)', '^_^', 'rare_obscure_tag']);
    assert.deepEqual(plain(a.unknown.map(t => t.key)), ['bleu_eyes']);
    assert.deepEqual(plain(a.other.map(t => t.kind)), ['extra', 'keyword']);
    assert.deepEqual(plain(a.duplicates.map(t => t.raw)), ['1girls']);
    assert.deepEqual(plain(a.rare.map(t => t.item.tag)), ['rare_obscure_tag']);
});

test('normalize keeps weights, escapes, LoRA, BREAK and line breaks', () => {
    const text = '(Blue Eyes:1.2), 1girls, <lora:foo:0.8>,\nBREAK\nartoria_pendragon_(fate), Saber_(Fate)';
    assert.equal(C.normalizePrompt(text, db, {spaces: false, escape: true}),
        '(blue_eyes:1.2), 1girl, <lora:foo:0.8>,\nBREAK\nartoria_pendragon_\\(fate\\), artoria_pendragon_\\(fate\\)');
    assert.equal(C.normalizePrompt('(Blue Eyes:1.2), long_hair', db, {spaces: true, escape: false}), '(blue eyes:1.2), long hair');
    assert.equal(C.normalizePrompt('(artoria:1.1)', db, {spaces: false, escape: false}), '(artoria_pendragon_\\(fate\\):1.1)', 'parentheses inside a weight group are always escaped');
});

test('format rules keep emoticons and escape only when asked', () => {
    assert.equal(C.formatTagText('long_hair', {spaces: true}), 'long hair');
    assert.equal(C.formatTagText('^_^', {spaces: true}), '^_^');
    assert.equal(C.formatTagText('0_0', {spaces: true}), '0_0');
    assert.equal(C.formatTagText('fate_(series)', {escape: true}), 'fate_\\(series\\)');
    assert.equal(C.formatTagText('fate_\\(series\\)', {escape: false}), 'fate_(series)');
    assert.equal(C.formatWeight(1.2), '1.2');
    assert.equal(C.formatWeight(1), '1');
    assert.equal(C.formatEntries([{tag: 'blue_eyes', weight: 1.25}, {tag: 'fate_(series)', weight: null}], {spaces: true, escape: false}), '(blue eyes:1.25), fate (series)');
    assert.equal(C.formatEntry({tag: 'fate_(series)', weight: 0.9}, {escape: false}), '(fate_\\(series\\):0.9)');
});

test('removal keeps tokens that would break a weight group', () => {
    const r = C.removeTokens('1girl, bleu_eyes, (zzz_unknown, smile:1.2), 1girls', db, t => t.kind === 'tag' && !t.item);
    assert.equal(r.text, '1girl, (zzz_unknown, smile:1.2), 1girls');
    assert.equal(r.removed, 1);
    assert.equal(r.kept, 1);
    const d = C.removeTokens('1girl, smile, 1girls,\nsmile', db, t => t.duplicate);
    assert.equal(d.text, '1girl, smile,');
    assert.equal(d.removed, 2);
});

test('replace and suggestions fix typos and multi-word tags', () => {
    assert.equal(C.suggestCandidates(db, 'bleu_eyes', 3)[0], 'blue_eyes');
    assert.equal(C.suggestCandidates(db, 'blue-eye', 3)[0], 'blue_eyes', 'alias via hyphen normalization');
    assert.ok(C.suggestCandidates(db, 'long_blue_hair', 5).includes('long_hair') || C.suggestCandidates(db, 'very_long_hair', 5).includes('long_hair'));
    assert.equal(C.replaceTokens('(bleu eyes:1.3), smile', db, {bleu_eyes: 'blue_eyes'}, {spaces: false, escape: true}), '(blue_eyes:1.3), smile');
    assert.equal(C.editDistance('bleu', 'blue', 2), 1, 'transposition counts once');
});

test('sorting puts subject count first, then character, copyright, artist, general, meta', () => {
    const entries = ['highres', 'wlop', 'blue_eyes', 'vocaloid', 'hatsune_miku', 'solo', '1girl'].map(tag => ({tag, weight: null}));
    assert.deepEqual(plain(C.sortEntries(entries, db).map(e => e.tag)), ['1girl', 'solo', 'hatsune_miku', 'vocaloid', 'wlop', 'blue_eyes', 'highres']);
});

test('prompt to builder entries keep explicit and emphasis weights', () => {
    const r = C.entriesFromPrompt('(blue eyes:1.2), ((smile)), [long_hair], <lora:x:1>, BREAK, 1girl', db);
    assert.deepEqual(plain(r.entries), [
        {tag: 'blue_eyes', weight: 1.2}, {tag: 'smile', weight: 1.21}, {tag: 'long_hair', weight: 0.91}, {tag: '1girl', weight: null},
    ]);
    assert.equal(r.skipped, 2);
});

test('random tags follow the pool weight mode and output format', () => {
    const zero = () => 0;
    assert.equal(C.randomTagText('blue_eyes', {weight: 'none'}, {spaces: true}), 'blue eyes');
    assert.equal(C.randomTagText('fate_(series)', {weight: 'fixed', wFixed: 1.2}, {spaces: false, escape: false}), '(fate_\\(series\\):1.2)');
    assert.equal(C.randomTagText('smile', {weight: 'random', wMin: 1.5, wMax: 0.8}, {}, zero), '(smile:0.80)');
    assert.deepEqual(plain(C.chooseRandom(['a', 'b', 'c'], 5, zero)), ['a', 'b', 'c']);
});

test('rating labels are recognised', () => {
    assert.equal(C.ratingLabel('rating:g'), 'General');
    assert.equal(C.ratingLabel('rating:e'), 'Explicit');
    assert.equal(C.ratingLabel('solo'), null);
});
