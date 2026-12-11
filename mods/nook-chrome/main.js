import { View, div, svg } from "gpui-kit";
import { h_flex } from "gpui-base";
import { agents, layout, theme, window } from "herdr";

function find(node, id) {
  if (node?.id === id) return node;
  for (const child of node?.children ?? []) {
    const found = find(child, id);
    if (found) return found;
  }
  return null;
}

export default class WorkspaceChrome extends View {
  render() {
    const t = theme(), w = window();
    const collapsed = (find(layout(), "sidebar")?.size?.px ?? 268) < 160;
    const attentionColor = "#dfbd75";
    const needs = agents().filter(a => a.status === "blocked").length;
    return h_flex().size_full().pl(14).pr(10).gap(8).items_center()
      .when(w?.platform === "macos" && !w.fullscreen && !collapsed, el => el.pl(76))
      .when(!collapsed, el => el.child(div().flex_1())
        .child(h_flex().h(26).px(6).gap(4).flex_none().items_center().rounded(5)
          .bg(needs > 0 ? attentionColor + "26" : t.chrome)
          .text_color(needs > 0 ? attentionColor : t.dim).text_size(12).font_semibold()
          .tooltip(`${needs} agents need attention`)
          .child(svg("mods/nook-tabs/lens.svg").size(15))
          .child(div().h_full().flex().items_center().child(String(needs)))));
  }
}
