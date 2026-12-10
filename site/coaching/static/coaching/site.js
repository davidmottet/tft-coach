// Menus, confirmations, critères et antisèche (confort), puis le lecteur de leçons et d’entraînement (nécessaire à ces deux pages).
document.addEventListener("DOMContentLoaded", () => {
  // Menu du compte : se ferme au clic ailleurs et avec Échap.
  const menus = [...document.querySelectorAll("[data-menu]")];
  document.addEventListener("click", ev => menus.forEach(m => { if (m.open && !m.contains(ev.target)) m.open = false; }));
  document.addEventListener("keydown", ev => { if (ev.key === "Escape") menus.forEach(m => { m.open = false; }); });

  // Sur téléphone, le menu défile de côté : la page en cours doit rester visible.
  const here = document.querySelector(".nav a.on");
  const nav = here && here.parentElement;
  if (nav && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = here.offsetLeft - nav.offsetLeft - (nav.clientWidth - here.offsetWidth) / 2;

  document.querySelectorAll("[data-confirm]").forEach(f => f.addEventListener("submit", ev => {
    if (!confirm(f.dataset.confirm)) ev.preventDefault();
  }));

  // Bilan de partie : la cause n’est demandée que pour une place de 5e à 8e.
  const causes = document.querySelector("[data-causes]");
  if (causes) {
    const sync = () => {
      const picked = document.querySelector("input[name=placement]:checked");
      causes.hidden = !picked || +picked.value < 5;
    };
    document.querySelectorAll("input[name=placement]").forEach(r => r.addEventListener("change", sync));
    sync();
  }

  // Bilan : avec une compo de référence, le nom de la compo ne se tape que pour « Autre chose ».
  const played = document.querySelector("[data-ref-played]");
  if (played) {
    const free = [...document.querySelectorAll("[data-comp-free]")];
    const typed = document.querySelector("input[name=comp]");
    const sync = () => {
      const picked = played.querySelector("input:checked");
      const show = picked ? picked.value === "autre" : !!(typed && typed.value.trim());
      free.forEach(el => { el.hidden = !show; });
    };
    played.querySelectorAll("input").forEach(r => r.addEventListener("change", sync));
    sync();
  }

  // Critères : le rond ouvre l’explication, comme la ligne elle-même (il ne se coche pas à la main).
  document.querySelectorAll(".crit-list .tick").forEach(tick => tick.addEventListener("click", () => {
    const more = tick.parentElement.querySelector("details");
    if (more) more.open = !more.open;
  }));

  // Antisèche : le stage choisi reste marqué, et l’écran peut rester allumé pendant la partie.
  const bar = document.querySelector(".stage-bar");
  if (bar) {
    const sync = () => bar.querySelectorAll("a").forEach(a => a.classList.toggle("on", a.hash === (location.hash || "#stages")));
    window.addEventListener("hashchange", sync);
    sync();
  }
  const wake = document.querySelector("[data-wake]");
  if (wake && "wakeLock" in navigator) {
    let lock = null, wanted = false;
    const show = () => { wake.setAttribute("aria-pressed", wanted); wake.textContent = wanted ? "Écran allumé" : "Garder l’écran allumé"; };
    const apply = async () => {
      try {
        if (wanted && !lock) { lock = await navigator.wakeLock.request("screen"); lock.addEventListener("release", () => { lock = null; }); }
        if (!wanted && lock) await lock.release();
      } catch (err) {
        // Refusé par le navigateur (réglage, économie d’énergie) : on le dit au lieu de laisser un bouton sans effet.
        wanted = false;
        wake.setAttribute("aria-pressed", "false");
        wake.textContent = "Écran allumé : refusé par ce navigateur";
        wake.disabled = true;
        return;
      }
      show();
    };
    wake.hidden = false;
    wake.addEventListener("click", () => { wanted = !wanted; apply(); });
    // Le navigateur relâche le verrou quand l’onglet passe derrière : on le reprend au retour.
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && wanted) apply(); });
  }

  const source = document.getElementById("player-data");
  if (source) player(JSON.parse(source.textContent), document.getElementById("player"));
});

// Lecteur : une étape à la fois. Une question compte si la première réponse est la bonne.
function player(P, root) {
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
  const questions = P.steps.filter(s => s.type !== "texte").length;
  const started = Date.now();
  let at = 0, asked = 0, correct = 0;
  document.getElementById("player-fallback")?.remove();

  const el = (tag, cls, html) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (html !== undefined) node.innerHTML = html;
    return node;
  };
  const button = (label, cls, onClick) => {
    const b = el("button", "btn " + (cls || ""), label);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  };

  function frame(body) {
    root.replaceChildren();
    const top = el("div", "player-top");
    const bar = el("div", "bar");
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-label", "Avancement");
    bar.setAttribute("aria-valuenow", Math.round(100 * at / P.steps.length));
    const fill = el("i");
    fill.style.width = (100 * at / P.steps.length) + "%";
    bar.append(fill);
    const quit = el("a", "", "Quitter");
    quit.href = P.back_url;
    top.append(bar, quit);
    root.append(top, body);
    window.scrollTo({top: 0});
  }

  function next() { at += 1; at < P.steps.length ? show() : finish(); }

  function feedback(card, ok, why, rightText) {
    const box = el("div", "feedback" + (ok ? "" : " no"));
    box.setAttribute("role", "status");
    box.append(el("b", "", ok ? "Exact." : (rightText ? "Pas tout à fait. " + rightText : "Pas tout à fait.")));
    if (why) box.append(el("p", "", why));
    const foot = el("div", "step-foot");
    const go = button(at + 1 < P.steps.length ? "Continuer" : "Voir mon résultat", "primary", next);
    foot.append(go);
    card.append(box, foot);
    go.focus();
  }

  function show() {
    const step = P.steps[at];
    const card = el("section", "step");
    if (step.type === "texte") {
      card.append(el("div", "prose", step.html));
      const foot = el("div", "step-foot");
      const go = button(at + 1 < P.steps.length ? "Continuer" : "Voir mon résultat", "primary", next);
      foot.append(go);
      card.append(foot);
      frame(card);
      return;
    }
    asked += 1;
    card.append(el("p", "count", "Question " + asked + " sur " + questions), el("p", "q", step.q));
    if (step.aide) {
      const aide = el("details", "aide");
      aide.append(el("summary", "", "Voir la table"), el("div", "prose", step.aide));
      card.append(aide);
    }
    if (step.type === "choix") choice(step, card);
    else if (step.type === "nombre") numeric(step, card);
    else matching(step, card);
    frame(card);
    card.querySelector("input, select")?.focus();
  }

  function choice(step, card) {
    const list = el("div", "opts");
    step.options.forEach((html, i) => {
      const b = el("button", "opt", html);
      b.type = "button";
      b.addEventListener("click", () => {
        const ok = i === step.bonne;
        if (ok) correct += 1;
        list.querySelectorAll("button").forEach((o, j) => {
          o.disabled = true;
          if (j === step.bonne) o.classList.add("right");
          else if (j === i) o.classList.add("wrong");
        });
        feedback(card, ok, step.why);
      });
      list.append(b);
    });
    card.append(list);
  }

  function numeric(step, card) {
    const form = el("form", "answer");
    const input = el("input");
    input.type = "number"; input.inputMode = "numeric"; input.required = true;
    input.setAttribute("aria-label", "Ta réponse");
    const send = el("button", "btn primary", "Valider");
    form.append(input);
    if (step.unite) form.append(el("span", "unit", step.unite));
    form.append(send);
    form.addEventListener("submit", ev => {
      ev.preventDefault();
      if (input.value === "") return;
      const ok = Number(input.value) === step.bonne;
      if (ok) correct += 1;
      input.readOnly = true; send.remove();
      feedback(card, ok, step.why, "La bonne réponse : " + step.bonne + (step.unite ? " " + step.unite : "") + ".");
    });
    card.append(form);
  }

  function matching(step, card) {
    const box = el("div", "match");
    const selects = step.left.map((html, i) => {
      const row = el("div");
      const name = el("span", "", html);
      const select = el("select");
      select.setAttribute("aria-label", name.textContent);
      select.append(new Option("Choisis…", ""));
      step.right.forEach((label, j) => { const o = new Option("", j); o.innerHTML = label; select.append(o); });
      row.append(name, select);
      box.append(row);
      return select;
    });
    const send = button("Valider", "primary", () => {
      let all = true;
      selects.forEach((select, i) => {
        const ok = select.value !== "" && +select.value === step.answer[i];
        all = all && ok;
        select.disabled = true;
        select.parentElement.classList.add(ok ? "right" : "wrong");
        if (!ok) select.parentElement.append(el("small", "", "C’était : " + step.right[step.answer[i]]));
      });
      if (all) correct += 1;
      send.remove();
      feedback(card, all, "");
    });
    send.disabled = true;
    box.addEventListener("change", () => { send.disabled = selects.some(s => s.value === ""); });
    const foot = el("div", "step-foot");
    foot.append(send);
    card.append(box, foot);
  }

  function finish() {
    const card = el("section", "step result");
    card.append(el("p", "count", P.kind === "lesson" ? "Fin de la leçon" : "Fin de la série"),
                el("p", "score", correct + " sur " + questions), el("p", "verdict", "Enregistrement…"));
    frame(card);
    root.querySelector(".bar i").style.width = "100%";
    const verdict = card.querySelector(".verdict");
    const foot = el("div", "step-foot");
    const link = (label, href, cls) => { const a = el("a", "btn " + (cls || ""), label); a.href = href; return a; };
    fetch(P.done_url, {
      method: "POST", headers: {"Content-Type": "application/json", "X-CSRFToken": csrf},
      body: JSON.stringify({correct: correct, total: questions, seconds: Math.round((Date.now() - started) / 1000)}),
    }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(res => {
      if (P.kind === "lesson") {
        verdict.textContent = res.passed ? "Leçon validée." : "Il faut " + P.pass_score + " % pour valider.";
        card.append(el("p", "muted", res.passed
          ? "Ton score : " + res.percent + " %."
          : "Ton score : " + res.percent + " %. Refais-la : les exercices tirés au sort changent à chaque fois."));
        if (res.passed) foot.append(link(P.next_label, P.next_url, "primary"), link("Refaire", location.href));
        else foot.append(link("Refaire la leçon", location.href, "primary"), link("Retour au parcours", P.back_url));
      } else {
        verdict.textContent = res.mastered ? "Acquis." : res.passed ? "Série réussie." : "Série à refaire.";
        card.append(el("p", "muted", res.mastered
          ? "Tu as réussi " + res.need + " séries d’affilée à " + P.pass_score + " % ou plus."
          : res.passed ? "Encore " + (res.need - res.streak) + " série" + (res.need - res.streak > 1 ? "s" : "") + " d’affilée à ce niveau, et c’est acquis."
          : "Il faut " + P.pass_score + " % ou plus. Ton score : " + res.percent + " %."));
        foot.append(link(P.next_label, P.next_url, "primary"), link("Retour à l’entraînement", P.back_url));
      }
      card.append(foot);
    }).catch(() => {
      verdict.textContent = "Résultat non enregistré.";
      card.append(el("p", "muted", "Le site n’a pas répondu. Recharge la page pour recommencer."));
      foot.append(link("Recharger", location.href, "primary"));
      card.append(foot);
    });
  }

  show();
}
