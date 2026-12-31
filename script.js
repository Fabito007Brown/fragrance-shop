(() => {
  const C = window.CATALOGO;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const plano = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const dinero = n => "$" + (Number.isInteger(n) ? n : n.toFixed(2));
  const calmado = matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Menú del teléfono */
  const menu = $(".accion-menu");
  menu.addEventListener("click", () => {
    const abierto = document.body.classList.toggle("menu-abierto");
    menu.setAttribute("aria-expanded", abierto);
  });
  document.addEventListener("keydown", ev => {
    if (ev.key === "Escape" && document.body.classList.contains("menu-abierto")) menu.click();
  });

  /* Mi pedido: se guarda en este navegador; los precios siempre salen del catálogo */
  const CLAVE = "pedido";
  const leer = () => {
    try {
      const guardado = JSON.parse(localStorage.getItem(CLAVE)) || [];
      return guardado.filter(l => C.productos[l.id]?.t.some(t => t[0] === l.ml) && l.n > 0);
    } catch { return []; }
  };
  let pedido = leer();
  const guardar = () => { try { localStorage.setItem(CLAVE, JSON.stringify(pedido)); } catch {} pintar(); };
  const dialogo = $("#pedido");
  const precioDe = l => C.productos[l.id].t.find(t => t[0] === l.ml)[1];

  function pintar() {
    const cuantos = pedido.reduce((s, l) => s + l.n, 0);
    const total = pedido.reduce((s, l) => s + l.n * precioDe(l), 0);
    const cuenta = $("[data-cuenta]");
    cuenta.textContent = cuantos;
    cuenta.hidden = !cuantos;
    $("[data-abrir-pedido]").setAttribute("aria-label", `Ver mi pedido, ${cuantos} ${cuantos === 1 ? "perfume" : "perfumes"}`);
    $("[data-vacio]").hidden = cuantos > 0;
    $("[data-pie]").hidden = !cuantos;
    $("[data-lista]").innerHTML = pedido.map((l, i) => {
      const p = C.productos[l.id];
      return `<li><a class="mini aroma-${p.f}" href="${esc(p.u)}" tabindex="-1" aria-hidden="true"><img src="${p.i}" alt=""></a>
        <div><p class="ficha-marca">${esc(p.m)}</p><p><a href="${esc(p.u)}">${esc(p.n)}</a></p><p class="nota">${l.ml}ml</p>
        <div class="cantidad"><button type="button" data-cambio="-1" data-i="${i}" aria-label="Quitar uno de ${esc(p.n)}">−</button><span>${l.n}</span><button type="button" data-cambio="1" data-i="${i}" aria-label="Agregar otro ${esc(p.n)}">+</button></div></div>
        <strong>${dinero(l.n * precioDe(l))}</strong></li>`;
    }).join("");
    $("[data-total]").textContent = dinero(total);
    const lineas = pedido.map(l => {
      const p = C.productos[l.id];
      return `- ${l.n} x ${p.m} ${p.n} de ${l.ml}ml: ${dinero(l.n * precioDe(l))}`;
    });
    $("[data-enviar]").href = `https://wa.me/${C.wa}?text=` +
      encodeURIComponent(`¡Hola! Estaba interesado en comprar:\n${lineas.join("\n")}\nTotal: ${dinero(total)}`);
  }

  function agregar(id, ml) {
    const p = C.productos[id];
    const linea = pedido.find(l => l.id === id && l.ml === ml);
    linea ? linea.n++ : pedido.push({ id, ml, n: 1 });
    guardar();
    $("[data-estado]").textContent = `${p.m} ${p.n} agregado al pedido`;
    dialogo.showModal();
  }

  document.addEventListener("click", ev => {
    const b = ev.target.closest("button");
    if (ev.target === dialogo) return dialogo.close();
    if (!b) return;
    if (b.dataset.agregar) {
      const elegido = b.closest(".producto") && $('input[name="ml"]:checked');
      agregar(b.dataset.agregar, elegido ? +elegido.value : C.productos[b.dataset.agregar].t[0][0]);
    } else if ("abrirPedido" in b.dataset) {
      dialogo.showModal();
    } else if ("cerrarPedido" in b.dataset) {
      dialogo.close();
    } else if (b.dataset.cambio) {
      const i = +b.dataset.i, d = b.dataset.cambio;
      pedido[i].n += +d;
      if (pedido[i].n < 1) pedido.splice(i, 1);
      guardar();
      ($(`[data-cambio="${d}"][data-i="${i}"]`) || $("[data-cerrar-pedido]")).focus();
    }
  });
  addEventListener("storage", ev => { if (ev.key === CLAVE) { pedido = leer(); pintar(); } });
  addEventListener("pageshow", ev => { if (ev.persisted) { pedido = leer(); pintar(); } });
  pintar();

  /* Página de producto: elegir tamaño */
  $$('input[name="ml"]').forEach(r => r.addEventListener("change", () => {
    $("[data-precio-actual]").textContent = r.dataset.precio;
    $("[data-comprar]").href = r.dataset.wa;
  }));

  /* Vitrina: elegir un aroma cambia las botellas de la repisa */
  const vitrina = $("#vitrina");
  if (vitrina) {
    const repisa = $("#repisa");
    let turno = 0;
    const listas = new Map();
    const cargar = id => {
      if (!listas.has(id)) { const i = new Image(); i.src = C.productos[id].i; listas.set(id, i.decode().catch(() => {})); }
      return listas.get(id);
    };
    /* Las botellas de los otros aromas se descargan al terminar la página, para que el cambio sea inmediato */
    addEventListener("load", () => Object.values(C.aromas).forEach(a => a.repisa.forEach(cargar)));
    const mostrar = aroma => {
      const datos = C.aromas[aroma];
      const mio = ++turno;
      $$(".chip", vitrina).forEach(c => c.setAttribute("aria-pressed", c.dataset.aroma === aroma));
      vitrina.className = `vitrina aroma-${aroma}`;
      const enlace = $("#ver-aroma");
      enlace.href = `search.html?aroma=${aroma}`;
      enlace.textContent = `Ver los ${datos.total} perfumes ${datos.plural}`;
      repisa.classList.add("saliendo");
      const imgs = datos.repisa.map(cargar);
      const espera = new Promise(r => setTimeout(r, calmado ? 0 : 190));
      const tope = new Promise(r => setTimeout(r, 1500));
      Promise.all([espera, Promise.race([Promise.all(imgs), tope])]).then(() => {
        if (mio !== turno) return;
        repisa.innerHTML = datos.repisa.map((id, i) => {
          const p = C.productos[id];
          return `<li style="--i:${i}"><a href="${esc(p.u)}"><span class="repisa-botella"><img class="botella" src="${p.i}" width="${p.w}" height="${p.h}" style="--alto:${p.a}%" alt=""></span><span class="etiqueta"><span>${esc(p.m)}</span><b>${esc(p.n)}</b><strong>${p.t.map(t => dinero(t[1])).join(" / ")}</strong></span></a></li>`;
        }).join("");
        repisa.scrollLeft = 0;
        repisa.classList.remove("saliendo");
        repisa.classList.add("entrando");
      });
    };
    $$(".chip", vitrina).forEach(c => c.addEventListener("click", () => mostrar(c.dataset.aroma)));
  }

  /* Filtros de la tienda y buscador */
  const barra = $("#filtros");
  if (barra) {
    const lista = $(".rejilla");
    const tarjetas = $$(".tarjeta", lista);
    const buscador = $("#buscar");
    const sel = n => $(`[data-filtro="${n}"]`, barra);
    const q = new URLSearchParams(location.search);
    const estado = { aroma: q.get("aroma") || "" };
    ["marca", "precio", "orden"].forEach(n => { if (sel(n) && q.get(n)) sel(n).value = q.get(n); if (sel(n) && sel(n).selectedIndex < 0) sel(n).value = ""; });
    if (buscador) buscador.value = q.get("q") || "";

    const aplicar = () => {
      const v = n => sel(n)?.value || "";
      const [min, max] = v("precio") ? v("precio").split("-").map(Number) : [0, Infinity];
      const palabras = plano(buscador?.value || "").split(/\s+/).filter(Boolean);
      let n = 0;
      tarjetas.forEach(t => {
        const d = t.dataset, precio = +d.precio;
        const ok = (!estado.aroma || d.aromas.split(" ").includes(estado.aroma))
          && (!v("marca") || d.marca === v("marca"))
          && precio >= min && (max === 9999 || precio <= max)
          && palabras.every(p => d.texto.includes(p));
        t.hidden = !ok;
        n += ok;
      });
      const orden = { menor: (a, b) => a.dataset.precio - b.dataset.precio, mayor: (a, b) => b.dataset.precio - a.dataset.precio, nombre: (a, b) => a.dataset.texto.localeCompare(b.dataset.texto) }[v("orden")];
      let filas = [...tarjetas];
      if (orden) filas.sort(orden);
      else if (estado.aroma) filas.sort((a, b) => b.dataset.aromas.startsWith(estado.aroma) - a.dataset.aromas.startsWith(estado.aroma));
      lista.append(...filas);
      $$(".chip", barra).forEach(c => c.setAttribute("aria-pressed", c.dataset.aroma === estado.aroma));
      $("[data-conteo]").textContent = `${n} ${n === 1 ? "perfume" : "perfumes"}`;
      $("[data-sin-resultados]").hidden = n > 0;
      const s = new URLSearchParams();
      if (estado.aroma) s.set("aroma", estado.aroma);
      ["marca", "precio", "orden"].forEach(k => v(k) && s.set(k, v(k)));
      if (buscador?.value.trim()) s.set("q", buscador.value.trim());
      try { history.replaceState(null, "", s.size ? "?" + s : location.pathname); } catch {}
    };
    $$(".chip", barra).forEach(c => c.addEventListener("click", () => { estado.aroma = estado.aroma === c.dataset.aroma ? "" : c.dataset.aroma; aplicar(); }));
    $$("select", barra).forEach(s => s.addEventListener("change", aplicar));
    buscador?.addEventListener("input", aplicar);
    $("[data-limpiar]").addEventListener("click", () => {
      estado.aroma = "";
      $$("select", barra).forEach(s => { s.value = ""; });
      if (buscador) buscador.value = "";
      aplicar();
    });
    aplicar();
    if (buscador && !location.search && matchMedia("(hover: hover)").matches) buscador.focus();
  }
})();
