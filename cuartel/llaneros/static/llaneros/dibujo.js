/* Dibujo a mano (rough.js), relojes en vivo y cuenta regresiva.
 *
 * Cualquier elemento con data-rough="caja|subrayado|pista|linea" recibe un SVG
 * superpuesto dibujado con rough.js. La semilla sale de data-seed, así que la
 * forma es siempre la misma (no "tiembla" en cada render). Se vuelve a dibujar
 * después de cada swap de HTMX (htmx.onLoad) y cuando cambia el tamaño.
 */
(function () {
  "use strict";

  var TINTA = "#2b2b2b";

  function semilla(texto) {
    var h = 2166136261;
    for (var i = 0; i < texto.length; i++) {
      h ^= texto.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return (Math.abs(h) % 2147483646) + 1;
  }

  function dibujar(el) {
    if (typeof rough === "undefined") return;
    var w = el.offsetWidth, h = el.offsetHeight;
    if (!w || !h) return;
    var tipo = el.dataset.rough;
    var clave = tipo + "|" + (el.dataset.seed || el.textContent.trim());
    var tamano = w + "x" + h;
    if (el.__rough === clave + "|" + tamano) return;  // nada cambió
    el.__rough = clave + "|" + tamano;

    var anterior = el.querySelector(":scope > svg.rough-capa");
    if (anterior) anterior.remove();

    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "rough-capa");
    svg.setAttribute("width", w);
    svg.setAttribute("height", h);
    svg.setAttribute("aria-hidden", "true");
    var rc = rough.svg(svg);
    var opciones = {
      seed: semilla(clave),
      stroke: el.dataset.roughColor || TINTA,
      strokeWidth: 1.8,
      roughness: 1.3,
      bowing: 1.2,
    };

    var forma;
    switch (tipo) {
      case "caja":
        forma = rc.rectangle(2, 2, w - 4, h - 4, Object.assign(opciones, { roughness: 1.6 }));
        break;
      case "subrayado":
        forma = rc.line(-2, h - 2, w + 4, h - 1, Object.assign(opciones, { strokeWidth: 1.6, roughness: 1.8 }));
        break;
      case "pista":
        forma = rc.line(0, h / 2, w, h / 2, Object.assign(opciones, {
          strokeLineDash: [9, 8], roughness: 0.8, strokeWidth: 1.6,
        }));
        break;
      default:
        forma = rc.line(0, h / 2, w, h / 2, opciones);
    }
    svg.appendChild(forma);
    el.insertBefore(svg, el.firstChild);
  }

  var observador = typeof ResizeObserver !== "undefined"
    ? new ResizeObserver(function (entradas) {
        entradas.forEach(function (e) { dibujar(e.target); });
      })
    : null;

  function dibujarDentro(raiz) {
    var elementos = Array.prototype.slice.call(raiz.querySelectorAll("[data-rough]"));
    if (raiz.matches && raiz.matches("[data-rough]")) elementos.push(raiz);
    elementos.forEach(function (el) {
      dibujar(el);
      if (observador && !el.__observado) {
        observador.observe(el);
        el.__observado = true;
      }
    });
  }

  /* --- Relojes y cuenta regresiva --------------------------------------- */
  var formatos = {};
  function formatoHora(zona) {
    if (!formatos[zona]) {
      formatos[zona] = new Intl.DateTimeFormat("es-MX", {
        hour: "2-digit", minute: "2-digit", hour12: false, timeZone: zona,
      });
    }
    return formatos[zona];
  }

  function dosDigitos(n) { return (n < 10 ? "0" : "") + n; }

  function textoCuenta(ms) {
    if (ms <= 0) return "¡ya empezó!";
    var s = Math.floor(ms / 1000);
    var d = Math.floor(s / 86400); s -= d * 86400;
    var h = Math.floor(s / 3600); s -= h * 3600;
    var m = Math.floor(s / 60); s -= m * 60;
    var partes = [];
    if (d) partes.push(d + (d === 1 ? " día" : " días"));
    partes.push(dosDigitos(h) + ":" + dosDigitos(m) + ":" + dosDigitos(s));
    return "en " + partes.join(" ");
  }

  function tic() {
    var ahora = new Date();
    document.querySelectorAll("[data-reloj]").forEach(function (el) {
      el.textContent = formatoHora(el.dataset.reloj).format(ahora);
    });
    document.querySelectorAll("[data-cuenta-regresiva]").forEach(function (el) {
      el.textContent = textoCuenta(new Date(el.dataset.cuentaRegresiva) - ahora);
    });
  }

  function iniciar() {
    tic();
    setInterval(tic, 1000);
    dibujarDentro(document.body);
    if (window.htmx) {
      // Se llama con cada fragmento nuevo que HTMX inserta tras un swap.
      htmx.onLoad(function (raiz) { dibujarDentro(raiz); tic(); });
    }
    // Cuando la fuente a mano termina de cargar cambian los tamaños.
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(function () { dibujarDentro(document.body); });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else {
    iniciar();
  }
})();
