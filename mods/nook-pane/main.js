// A pane's header, for layouts that frame their panes:
//   { "tab": "active", "pane": { "header": { "content": { "mod": "pane" } } } }
// Shows the program's icon (the app's program table), the agent's name or
// the terminal's title, the folder, and the agent's status; buttons split, zoom and close
// this pane. Props from the app: { pane, terminal }. Click: focus the pane.

import { View, div, svg, image } from "gpui-kit";
import { h_flex } from "gpui-base";
import { panes, props, run, theme, home, terminals } from "herdr";

function formatTokens(tokens) {
  return String(tokens).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

function contextUsage(p) {
  const app = p.app === "claude" ? "claude-code" : p.app;
  if (!p.terminal || !["codex", "claude-code", "antigravity"].includes(app)) return null;
  // Codex updates the terminal title during a turn. Its separate "used"
  // token counter is cumulative and cannot describe context occupancy.
  const live = app === "codex" && /(?:^|\s[|·]\s)Context (100|[1-9]?\d)% (used|left)(?=\s[|·]\s|$)/i.exec(p.title ?? "");
  let reported, reading;
  if (live) {
    reported = live[2].toLowerCase() === "left" ? 100 - Number(live[1]) : Number(live[1]);
    reading = { text: `Context ${reported}%`, detail: "Context usage reported by Codex" };
    if (p.status === "working") return reading;
  }
  const terminal = terminals().find(terminal => terminal.address === p.terminal);
  const label = terminal?.labels?.["nook.context"];
  const match = typeof label === "string" && /^(codex|claude-code|antigravity):([0-9]+):([0-9]+)$/.exec(label);
  if (!match || match[1] !== app) return reading ?? null;
  const used = Number(match[2]);
  const size = Number(match[3]);
  if (!Number.isSafeInteger(used) || !Number.isSafeInteger(size) || size < 1) return reading ?? null;
  const percent = Math.min(100, Math.round(used / size * 100));
  if (reading && reported !== percent) return reading;
  const snapshot = app === "codex" && p.status === "working";
  return {
    text: `${snapshot ? "Last context" : "Context"} ${percent}% · ${formatTokens(used)} tokens`,
    detail: `${formatTokens(used)} / ${formatTokens(size)} context tokens`,
  };
}

function icon(p, size, color) {
  if (!p?.icon) return null;
  return p.tint ? svg(p.icon).size(size).flex_none().text_color(color) : image(p.icon).w(size).h(size).flex_none();
}

function folder(cwd) {
  if (!cwd) return "";
  const h = home();
  return cwd === h ? "~" : cwd.startsWith(h + "/") ? "~" + cwd.slice(h.length) : cwd;
}

export default class Pane extends View {
  init() { this.hovered = false; }

  me() {
    const id = props()?.pane;
    return panes().find(p => p.pane === id);
  }

  button(t, id, icon, command, args) {
    return div()
      .id(id)
      .p(3)
      .rounded(4)
      .text_color(t.dim)
      .hover((s) => s.bg(t.hover).text_color(t.foreground))
      .on_click((_e, cx) => {
        cx.stop_propagation();
        run(command, args);
      })
      .child(svg(`mods/pane/${icon}.svg`).size(14));
  }

  render(cx) {
    const t = theme();
    const p = this.me();
    if (!p) return div();
    const name = p.name || ((p.program?.agent || p.program?.shell) && p.program.name) || p.title || p.program?.name || "shell";
    const pic = icon(p.program, 14, t.dim);
    const st = p.status;
    const pane = p.pane;
    const usage = contextUsage(p);
    return h_flex()
      .id(`pane-head-${pane}`)
      .size_full()
      .px(10)
      .gap(8)
      .items_center()
      .overflow_hidden()
      .bg(t.background + "66" /* nook-opacity:pane_header */)
      .text_size(12)
      .on_hover((hovered, cx) => { this.hovered = hovered; cx.notify(); })
      .on_click(() => run("pane.focus", { pane }))
      .when(Boolean(pic), (el) => el.child(pic))
      .child(div().flex_none().truncate().max_w(260).font_medium().text_color(t.foreground).child(name))
      .child(div().max_w(320).min_w(0).truncate().text_color(t.dim).child(folder(p.cwd)))
      .when(Boolean(p.branch), el => el.child(h_flex().flex_none().gap(4).items_center().text_color(t.dim)
        .tooltip(`Branch: ${p.branch}`)
        .child(svg("mods/workspace-chrome/branch.svg").size(12))
        .child(div().flex_none().whitespace_nowrap().child(p.branch))))
      .when(Boolean(usage), el => el.child(div().flex_none().whitespace_nowrap()
        .text_color(t.dim).tooltip(usage.detail).child(usage.text)))
      .child(div().flex_1())
      .when(st === "working", el => el.child(svg("mods/workspace-chrome/spinner.svg").size(12).flex_none().text_color(t.working).spin(900)))
      .when(st === "blocked", el => el.child(div().flex_none().px(6).h(18).flex().items_center().rounded(5).bg(t.blocked + "26").text_size(10.5).font_semibold().text_color(t.blocked).child("Needs you")))
      .when(st === "done", el => el.child(div().size(7).flex_none().rounded(4).bg(t.done)))
      .when(this.hovered, el => el
        .child(this.button(t, `ph-r-${pane}`, "split-right", "pane.split", { direction: "right", pane }))
        .child(this.button(t, `ph-d-${pane}`, "split-down", "pane.split", { direction: "down", pane }))
        .child(this.button(t, `ph-z-${pane}`, p.zoomed ? "unzoom" : "zoom", "pane.zoom", { pane }))
        .child(this.button(t, `ph-x-${pane}`, "close", "pane.close", { pane })));
  }
}
