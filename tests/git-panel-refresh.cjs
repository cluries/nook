const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const tick = () => new Promise(resolve => setImmediate(resolve));
const ok = stdout => ({ code: 0, stdout });

function load(context, mod) {
  const source = fs.readFileSync(`mods/nook-${mod}/main.js`, 'utf8')
    .replace(/^import .*;\n/gm, '')
    .replace('export default class ', 'class ');
  return vm.runInContext(`(() => { ${source}\n return { repoStatus, ViewClass: ${mod === 'files' ? 'Files' : 'Changes'} }; })()`, context);
}

function hostTasks() {
  const jobs = [];
  const cx = {
    spawn(fn) {
      let done = false;
      jobs.push(Promise.resolve().then(() => fn(cx)).finally(() => { done = true; }));
      return { is_done: () => done };
    },
    sleep: tick,
    notify() {},
    focus_handle() {},
    timer: { every() {} },
  };
  return { cx, jobs };
}

test('shared Git scans and independent Changes visits', async () => {
  let now = 100, active = true, calls = 0;
  const clock = { now: () => now };
  const context = vm.createContext({
    View: class {}, layout: () => null, Date: clock, window: () => ({ active }),
    exec: async (command, args) => {
      assert.equal(command, 'git');
      assert(args.includes('status'));
      calls++;
      now += 1000;
      return ok('');
    },
  });
  const files = load(context, 'files');
  const changes = load(context, 'changes');
  const { cx } = hostTasks();
  const request = { after: 0, visiting: false, urgent: false, allowInactive: false };
  const [filesScan, changesScan] = await Promise.all([
    files.repoStatus('/repo', null, request, cx, () => true),
    changes.repoStatus('/repo', null, request, cx, () => true),
  ]);
  assert.equal(calls, 1, 'both panels share one in-flight scan');
  assert.equal(filesScan, changesScan);
  assert.equal(filesScan.watchAt, 6100, 'a slow Git scan backs off filesystem refreshes');
  now = 1200;
  assert.equal(await changes.repoStatus('/repo', null, { ...request, after: 1101 }, cx, () => true), filesScan);
  active = false;
  assert.equal(await changes.repoStatus('/other', null, request, cx, () => true), null);
  assert.equal(calls, 1, 'a background refresh does not start Git');
  active = true;
  await files.repoStatus('/repo', 'remote', request, cx, () => true);
  assert.equal(calls, 2, 'identical paths on different machines keep separate scan results');

  let cwd = '/old';
  let finishOld, oldStarted;
  const waitingForOld = new Promise(resolve => { oldStarted = resolve; });
  const panelContext = vm.createContext({
    View: class {}, layout: () => null, Date: { now: () => ++now }, window: () => ({ active: true }),
    spaces: () => [{ active: true, id: cwd, machine: 'remote', folder: cwd }],
    focused: () => null,
    InputState: { new: () => ({ on() {}, set_value() {} }) },
    exec: async (_command, args, options) => {
      if (args.includes('--show-toplevel')) return ok(options.cwd);
      assert(args.includes('status'));
      return ok('?? note.txt\0');
    },
    readTextFile: async path => {
      if (path === '/old/note.txt') return new Promise(resolve => { finishOld = resolve; oldStarted(); });
      return 'new visit';
    },
  });
  const { ViewClass } = load(panelContext, 'changes');
  const panel = new ViewClass();
  const tasks = hostTasks();
  panel.init({}, tasks.cx);
  await waitingForOld;
  const oldLoad = tasks.jobs[0];
  cwd = '/new';
  panel.refresh(tasks.cx);
  await tasks.jobs.at(-1);
  assert.equal(panel.root, '/new');
  assert(panel.rows.some(row => row.text === 'new visit'));
  finishOld('old visit');
  await oldLoad;
  assert(panel.rows.some(row => row.text === 'new visit'), 'the obsolete preview cannot repaint the current panel');
});

for (const mod of ['files', 'changes']) {
  test(mod + ' pauses when hidden and catches up once on return', () => {
    const body = { id: 'panel-body', active: mod };
    const panel = { id: 'panel', hidden: false, children: [body] };
    const context = vm.createContext({
      View: class {}, layout: () => ({ children: [panel] }), window: () => ({ active: true }),
    });
    const view = new (load(context, mod).ViewClass)();
    let cancelled = 0, refreshed = 0;
    view.context = { pollAt: 0, watch: { pending: { cancel() { cancelled++; } } } };
    view.refresh = () => {
      refreshed++;
      view.context.catchUp = false;
      view.context.pollAt = Infinity;
    };
    panel.hidden = true;
    view.refreshIfDue();
    panel.hidden = false;
    body.active = mod === 'files' ? 'changes' : 'files';
    view.refreshIfDue();
    assert.equal(cancelled, 1);
    assert.equal(refreshed, 0);
    body.active = mod;
    view.refreshIfDue();
    view.refreshIfDue();
    assert.equal(refreshed, 1);
  });
}
