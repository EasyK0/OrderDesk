/* OrderDesk snippet tools, shared by the local panel and the browser demo.
 *
 * OD.proposal(el, opts)  a proposed reply the operator can rebuild: remove or add
 *                        snippets, edit the sentences about this message, see it live.
 * OD.library(el, api)    the snippet editor: change texts, add your own snippets,
 *                        choose which snippets answer which situation.
 *
 * `api` hides the backend (HTTP in the panel, Python in the browser in the demo):
 *   load() -> library, saveSnippet({name, kind, summary, body}) -> library | {error},
 *   deleteSnippet(name) -> library | {error}, saveReplies(proposals, replies) -> library | {error},
 *   compose(line, closing) -> {html, warnings}
 * Every call may return a value or a promise.
 */
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const T = {
    en: {
      inMail: "Snippets in this email", add: "Add a snippet…", about: "About this message (edit freely)",
      copy: "Copy text", copied: "Copied", select: "Select the text and copy it",
      snippets: "Snippets", newSnippet: "New snippet", name: "Name (command)", kind: "Kind", summary: "What it is for",
      body: "Text", save: "Save", del: "Delete", delAsk: "Delete the snippet {name}?", loseAsk: "The changes to this snippet are not saved. Leave them?", saved: "Saved", deleted: "Deleted",
      when: "Which snippets answer which situation", whenHelp: "Snippet names, like a composer line. Empty: no proposal for that situation.",
      sentences: "Sentences about problems", sentencesHelp: "Filled from the order. Placeholders you can use:",
      saveReplies: "Save situations and sentences", filter: "Filter snippets", prices: "Price lines (kept as they are)",
      kinds: { opening: "order opening", intro: "introduction", valves: "valve set", text: "text", footer: "footer" },
      bodyHelp: "**bold**, !!red bold!!. An order opening needs {lead_time}.",
    },
    pl: {
      inMail: "Formułki w tym mailu", add: "Dodaj formułkę…", about: "O tej wiadomości (możesz zmienić)",
      copy: "Kopiuj tekst", copied: "Skopiowano", select: "Zaznacz tekst i skopiuj",
      snippets: "Formułki", newSnippet: "Nowa formułka", name: "Nazwa (komenda)", kind: "Rodzaj", summary: "Do czego służy",
      body: "Treść", save: "Zapisz", del: "Usuń", delAsk: "Usunąć formułkę {name}?", loseAsk: "Zmiany w tej formułce nie są zapisane. Porzucić je?", saved: "Zapisano", deleted: "Usunięto",
      when: "Jakie formułki w jakiej sytuacji", whenHelp: "Nazwy formułek, jak w kompozytorze. Puste pole: brak propozycji w tej sytuacji.",
      sentences: "Zdania o problemach", sentencesHelp: "Uzupełniane danymi z zamówienia. Możesz użyć:",
      saveReplies: "Zapisz sytuacje i zdania", filter: "Szukaj formułki", prices: "Linie cen (zostają bez zmian)",
      kinds: { opening: "otwarcie zamówienia", intro: "wstęp", valves: "zestaw zaworów", text: "tekst", footer: "stopka" },
      bodyHelp: "**pogrubienie**, !!czerwone pogrubienie!!. Otwarcie zamówienia potrzebuje {lead_time}.",
    },
  };

  const css = `
  .od-chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
  .od-chip{display:inline-flex;align-items:center;gap:4px;border:1px solid var(--line,#ccd);border-radius:999px;padding:2px 4px 2px 10px;font-size:13px}
  .od-chip button{all:unset;cursor:pointer;width:20px;height:20px;border-radius:50%;text-align:center;line-height:20px;color:var(--muted,#667)}
  .od-chip button:hover{background:var(--line,#ccd)}
  .od select,.od input,.od textarea{font:inherit;font-size:14px;color:inherit;background:var(--bg,#f4f5f7);border:1px solid var(--line,#ccd);border-radius:7px;padding:6px 8px;max-width:100%}
  .od textarea{width:100%;min-height:70px;resize:vertical;font-size:13px;line-height:1.5}
  .od label{display:grid;gap:3px;font-size:12px;font-weight:600;color:var(--muted,#667)}
  .od .od-grid{display:grid;gap:10px;min-width:0}
  .od .od-grid > *,.od .od-two > *{min-width:0}
  .od select{width:100%}
  .od select,.od input,.od textarea{font-weight:400}
  .od .od-two{display:grid;grid-template-columns:minmax(0,260px) minmax(0,1fr);gap:16px}
  @media (max-width:760px){.od .od-two{grid-template-columns:1fr}}
  .od .od-list{display:grid;gap:2px;max-height:420px;overflow:auto}
  .od .od-item{all:unset;cursor:pointer;padding:6px 8px;border-radius:6px;font-size:13px;display:grid}
  .od .od-item small{color:var(--muted,#667);font-size:12px}
  .od .od-item.sel,.od .od-item:hover{background:var(--accent-soft,var(--sel,#e3ecfb))}
  .od .od-item:focus-visible{outline:2px solid var(--accent,#1f5fbf)}
  .od .od-msg{font-size:13px;min-height:1.4em}
  .od .od-err{color:var(--bad,#a02020)}
  .od .od-ok{color:var(--ok,#1d7a46)}
  .od .od-help{font-size:12px;color:var(--muted,#667);margin:0}
  .od .od-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
  .od .od-sit{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:8px;align-items:center;font-size:13px}
  @media (max-width:760px){.od .od-sit{grid-template-columns:1fr}}
  .od .od-preview{background:var(--mail-bg,#fff);color:var(--mail-fg,#111);border:1px solid var(--line,#ccd);border-radius:8px;padding:16px;overflow-wrap:anywhere}
  .od h4{font-size:14px;margin:14px 0 6px}`;
  function addStyle() {
    if (document.getElementById("od-style")) return;
    const s = document.createElement("style");
    s.id = "od-style";
    s.textContent = css;
    document.head.appendChild(s);
  }

  async function proposal(el, opts) {
    addStyle();
    const t = T[opts.lang] || T.en;
    let commands = (opts.line || "").split(/\s+/).filter(Boolean);
    const lib = await opts.api.load();
    const byName = Object.fromEntries(lib.snippets.map((s) => [s.name, s]));
    el.classList.add("od");
    el.innerHTML = `<div class="od-grid">
      <label>${esc(t.inMail)}<div class="od-chips" data-chips></div></label>
      <select data-add aria-label="${esc(t.add)}"><option value="">${esc(t.add)}</option>${lib.snippets.map((s) => `<option value="${esc(s.name)}">${esc(s.name)} · ${esc(s.summary)}</option>`).join("")}</select>
      <label>${esc(t.about)}<textarea data-closing>${esc(opts.closing || "")}</textarea></label>
      <div class="od-preview" data-preview></div>
      <div class="od-row"><button type="button" class="ghost" data-copy>${esc(t.copy)}</button><span class="od-msg" data-msg></span></div>
    </div>`;
    const q = (k) => el.querySelector(`[data-${k}]`);
    let last = { text: "" }, turn = 0;
    async function render() {
      const mine = ++turn;
      q("chips").innerHTML = commands.map((c, i) =>
        `<span class="od-chip" title="${esc(byName[c]?.summary || "")}">${esc(c)}<button type="button" data-rm="${i}" aria-label="${esc(t.del)} ${esc(c)}">×</button></span>`).join("");
      q("chips").querySelectorAll("[data-rm]").forEach((b) => b.addEventListener("click", () => { commands.splice(+b.dataset.rm, 1); render(); }));
      const out = await opts.api.compose(commands.join(" "), q("closing").value);
      if (mine !== turn) return;  // a newer change is on its way
      last = out;
      q("preview").innerHTML = out.html || "";
      q("msg").textContent = (out.warnings || []).join(" ");
    }
    q("add").addEventListener("change", (e) => { if (e.target.value) { commands.push(e.target.value); e.target.value = ""; render(); } });
    let timer;
    q("closing").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(render, 250); });
    q("copy").addEventListener("click", () => {
      const text = last.text || q("preview").innerText;
      Promise.resolve().then(() => navigator.clipboard.writeText(text)).then(
        () => { q("msg").textContent = t.copied; },
        () => { const r = document.createRange(); r.selectNodeContents(q("preview")); const s = getSelection(); s.removeAllRanges(); s.addRange(r); q("msg").textContent = t.select; });
    });
    await render();
  }

  async function library(el, api) {
    addStyle();
    el.classList.add("od");
    let lib = await api.load();
    const t = T[lib.language] || T.en;
    let current = null;
    el.innerHTML = `<div class="od-two">
      <div class="od-grid">
        <input data-filter placeholder="${esc(t.filter)}" aria-label="${esc(t.filter)}">
        <div class="od-list" data-list></div>
        <button type="button" class="ghost" data-new>${esc(t.newSnippet)}</button>
      </div>
      <form class="od-grid" data-form>
        <div class="od-row">
          <label style="flex:1 1 180px">${esc(t.name)}<input data-sname required></label>
          <label style="flex:1 1 160px">${esc(t.kind)}<select data-kind>${lib.kinds.map((k) => `<option value="${k}">${esc(t.kinds[k] || k)}</option>`).join("")}</select></label>
        </div>
        <label>${esc(t.summary)}<input data-summary></label>
        <label>${esc(t.body)}<textarea data-body style="min-height:180px"></textarea></label>
        <p class="od-help">${esc(t.bodyHelp)}</p>
        <p class="od-help" data-prices></p>
        <div class="od-row"><button type="submit">${esc(t.save)}</button><button type="button" class="ghost" data-del>${esc(t.del)}</button><span class="od-msg" data-msg></span></div>
      </form>
    </div>
    <h4>${esc(t.when)}</h4><p class="od-help">${esc(t.whenHelp)}</p>
    <div class="od-grid" data-sits></div>
    <h4>${esc(t.sentences)}</h4><div class="od-grid" data-reps></div>
    <div class="od-row" style="margin-top:10px"><button type="button" data-savereps>${esc(t.saveReplies)}</button><span class="od-msg" data-msg2></span></div>
    <datalist id="od-names"></datalist>`;
    const q = (k) => el.querySelector(`[data-${k}]`);
    const say = (k, text, ok) => { q(k).textContent = text; q(k).className = "od-msg " + (ok ? "od-ok" : "od-err"); };

    const fields = () => ["sname", "kind", "summary", "body"].map((k) => q(k).value).join("\n");
    let filled = null;
    const leave = () => filled === null || fields() === filled || confirm(t.loseAsk);

    function fill(s) {
      current = s ? s.name : null;
      q("sname").value = s ? s.name : "";
      q("sname").readOnly = !!s;
      q("kind").value = s ? s.kind : "text";
      q("kind").disabled = !!s;
      q("summary").value = s ? s.summary : "";
      q("body").value = s ? s.body : "";
      q("prices").textContent = s && s.prices.length ? `${t.prices}: ${s.prices.join("; ")}` : "";
      q("del").hidden = !s;
      filled = fields();
      el.querySelectorAll(".od-item").forEach((b) => b.classList.toggle("sel", b.dataset.name === current));
    }
    function renderList() {
      const f = q("filter").value.toLowerCase();
      q("list").innerHTML = lib.snippets.filter((s) => !f || (s.name + " " + s.summary + " " + s.body).toLowerCase().includes(f))
        .map((s) => `<button type="button" class="od-item${s.name === current ? " sel" : ""}" data-name="${esc(s.name)}">${esc(s.name)}<small>${esc(t.kinds[s.kind] || s.kind)} · ${esc(s.summary)}</small></button>`).join("");
      q("list").querySelectorAll(".od-item").forEach((b) => b.addEventListener("click", () => { if (leave()) fill(lib.snippets.find((s) => s.name === b.dataset.name)); }));
      el.querySelector("#od-names").innerHTML = lib.snippets.map((s) => `<option value="${esc(s.name)}">`).join("");
    }
    function renderReplies() {
      q("sits").innerHTML = lib.situations.map((s) =>
        `<div class="od-sit"><span>${esc(s.label)} <small class="od-help">(${esc(s.key)})</small></span><input data-sit="${esc(s.key)}" list="od-names" value="${esc(lib.proposals[s.key] || "")}" aria-label="${esc(s.label)}"></div>`).join("");
      q("reps").innerHTML = lib.replies.map((r) =>
        `<label>${esc(r.label)}<textarea data-rep="${esc(r.key)}">${esc(r.text)}</textarea>${r.placeholders.length ? `<span class="od-help" style="font-weight:400">${esc(t.sentencesHelp)} ${esc(r.placeholders.join(" "))}</span>` : ""}</label>`).join("");
    }
    function refresh(next) { lib = next; renderList(); renderReplies(); }

    window.addEventListener("beforeunload", (e) => { if (filled !== null && fields() !== filled) e.preventDefault(); });
    q("filter").addEventListener("input", renderList);
    q("new").addEventListener("click", () => { if (leave()) { fill(null); q("sname").focus(); } });
    q("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const out = await api.saveSnippet({ name: q("sname").value.trim(), kind: q("kind").value, summary: q("summary").value, body: q("body").value });
      if (out.error) return say("msg", out.error, false);
      const name = q("sname").value.trim().toLowerCase();
      refresh(out); fill(lib.snippets.find((s) => s.name === name)); say("msg", t.saved, true);
    });
    q("del").addEventListener("click", async () => {
      if (!confirm(t.delAsk.replace("{name}", () => current))) return;
      const out = await api.deleteSnippet(current);
      if (out.error) return say("msg", out.error, false);
      refresh(out); fill(null); say("msg", t.deleted, true);
    });
    q("savereps").addEventListener("click", async () => {
      const proposals = {}, replies = {};
      el.querySelectorAll("[data-sit]").forEach((i) => { if (i.value.trim()) proposals[i.dataset.sit] = i.value.trim(); });
      el.querySelectorAll("[data-rep]").forEach((a) => { if (a.value.trim()) replies[a.dataset.rep] = a.value.trim(); });
      const out = await api.saveReplies(proposals, replies);
      if (out.error) return say("msg2", out.error, false);
      refresh(out); say("msg2", t.saved, true);
    });
    renderList(); renderReplies(); fill(lib.snippets[0] || null);
  }

  window.OD = { proposal, library };
})();
