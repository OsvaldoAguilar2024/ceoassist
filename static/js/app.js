// CEO Assistant: la pantalla de "Mi asistente". Voz (copiada de voz.js de AcompañApp), borrador "Esto entendí",
// marcar hecho y activar avisos (Web Push).
'use strict';
// Menú de la cuenta y ventanas (antes con flowbite.min.js, 136 KB; ahora estas pocas líneas).
(function () {
  const fondo = document.createElement('div');
  fondo.className = 'fixed inset-0 z-30 hidden bg-gray-900/50 lg:hidden';
  document.body.appendChild(fondo);
  const cerrarVentanas = () => document.querySelectorAll('[data-modal-hide]').forEach((b) => { const m = document.getElementById(b.dataset.modalHide); if (m && !m.classList.contains('hidden')) b.click(); });
  fondo.addEventListener('click', () => { cerrarVentanas(); });
  document.addEventListener('click', (e) => {
    const d = e.target.closest('[data-dropdown-toggle]');
    document.querySelectorAll('[data-desplegado]').forEach((m) => { if (!d || m.id !== d.dataset.dropdownToggle) { m.classList.add('hidden'); m.removeAttribute('data-desplegado'); } });
    if (d) { const m = document.getElementById(d.dataset.dropdownToggle); if (m) { const ver = m.classList.toggle('hidden'); if (!ver) m.setAttribute('data-desplegado', ''); else m.removeAttribute('data-desplegado'); } return; }
    const v = e.target.closest('[data-modal-toggle],[data-modal-hide]');
    if (v) { const m = document.getElementById(v.dataset.modalToggle || v.dataset.modalHide); if (m) { const abrir = !!v.dataset.modalToggle && m.classList.contains('hidden'); m.classList.toggle('hidden', !abrir); m.classList.toggle('flex', abrir); fondo.classList.toggle('hidden', !abrir); fondo.classList.remove('lg:hidden'); if (!abrir) fondo.classList.add('lg:hidden'); } }
  });
  if (/[?&]mas=1\b/.test(location.search)) abrir(null);  // «‹ Más»: vuelve a la pantalla con la hoja abierta
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { cerrarVentanas(); } });
})();
// Hoja inferior «Más» (celular): sube desde abajo sobre un fondo oscuro. Se cierra con el fondo, Escape, la X o deslizando hacia abajo.
(function () {
  const hoja = document.getElementById('hojaMas'); if (!hoja) return;
  const panel = hoja.querySelector('.hoja-panel');
  const quieto = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  let abre = null, cerrando = 0;
  const foco = () => Array.from(panel.querySelectorAll('a[href],button:not([disabled])')).filter((x) => x.offsetParent !== null);
  const marcar = (v) => document.querySelectorAll('[data-hoja-abrir]').forEach((b) => b.setAttribute('aria-expanded', v ? 'true' : 'false'));
  function abrir(origen) {
    if (!hoja.hidden && hoja.classList.contains('abierta')) return;
    clearTimeout(cerrando); abre = origen || document.activeElement;
    hoja.hidden = false; panel.style.transform = ''; hoja.style.setProperty('--arrastre', '0');
    void hoja.offsetHeight; hoja.classList.add('abierta'); marcar(true);
    const a = panel.querySelector('.activo') || panel.querySelector('a'); (a || panel).focus({ preventScroll: true });
  }
  function cerrar(devolver) {
    if (hoja.hidden) return;
    hoja.classList.remove('abierta'); panel.style.transform = ''; marcar(false);
    cerrando = setTimeout(() => { hoja.hidden = true; }, quieto ? 0 : 280);
    if (devolver !== false && abre && abre.focus) abre.focus({ preventScroll: true });
  }
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-hoja-abrir]'); if (b) { e.preventDefault(); abrir(b); return; }
    if (e.target.closest('[data-hoja-cerrar]')) cerrar(); else if (e.target.closest('.hoja-item')) cerrar(false);
  });
  document.addEventListener('keydown', (e) => {
    if (hoja.hidden) return;
    if (e.key === 'Escape') { e.stopPropagation(); cerrar(); return; }
    if (e.key !== 'Tab') return;
    const f = foco(); if (!f.length) return;
    const i = f.indexOf(document.activeElement);
    if (e.shiftKey && (i <= 0)) { e.preventDefault(); f[f.length - 1].focus(); } else if (!e.shiftKey && (i === f.length - 1 || i < 0)) { e.preventDefault(); f[0].focus(); }
  }, true);
  // Deslizar hacia abajo: desde el asa/cabecera siempre; desde el contenido solo si ya está arriba del todo.
  let y0 = null, dy = 0, desde = null;
  panel.addEventListener('touchstart', (e) => { desde = e.target.closest('.hoja-asa,.hoja-cab') ? 'asa' : 'cuerpo'; y0 = e.touches[0].clientY; dy = 0; panel.style.transition = 'none'; }, { passive: true });
  panel.addEventListener('touchmove', (e) => {
    if (y0 === null) return; dy = e.touches[0].clientY - y0;
    const cuerpo = panel.querySelector('.hoja-cuerpo');
    if (dy <= 0 || (desde === 'cuerpo' && cuerpo.scrollTop > 0)) { dy = 0; panel.style.transform = ''; return; }
    panel.style.transform = 'translateY(' + dy + 'px)'; if (e.cancelable) e.preventDefault();
  }, { passive: false });
  const soltar = () => { if (y0 === null) return; panel.style.transition = ''; const fin = dy > Math.min(120, panel.offsetHeight / 3); y0 = null; if (fin) cerrar(); else panel.style.transform = ''; dy = 0; };
  panel.addEventListener('touchend', soltar); panel.addEventListener('touchcancel', soltar);
  // Si la pantalla pasa a escritorio con la hoja abierta, se cierra.
  if (window.matchMedia) matchMedia('(min-width: 1024px)').addEventListener('change', (m) => { if (m.matches) { hoja.hidden = true; hoja.classList.remove('abierta'); marcar(false); } });
})();
(function () {
  const P = (window.CEO && window.CEO.prefijo) || '';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const csrf = () => { const m = document.cookie.match(/(?:^|; )ceo_csrf=([^;]+)/); return m ? decodeURIComponent(m[1]) : (window.CEO && window.CEO.csrf) || ''; };
  async function post(url, datos, crudo) {
    const r = await fetch(P + url, { method: 'POST', credentials: 'same-origin', headers: crudo ? { 'X-CSRFToken': csrf(), 'Content-Type': datos.type } : { 'X-CSRFToken': csrf(), 'Content-Type': 'application/json' }, body: crudo ? datos : JSON.stringify(datos || {}) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(j.error || 'No se pudo. Intenta de nuevo.'); e.datos = j; throw e; }
    return j;
  }

  // ---------- Modo oscuro (flowbite-admin-dashboard) ----------
  const tema = $('tema');
  if (tema) tema.addEventListener('click', () => {
    const oscuro = document.documentElement.classList.toggle('dark');
    try { localStorage.setItem('tema', oscuro ? 'oscuro' : 'claro'); } catch (_) {}
  });

  // ---------- Marcar hecho ----------
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-hecho]');
    if (!b) return;
    e.preventDefault();
    if (b.dataset.pago !== undefined && !b.dataset.deshacer) {
      // "Ya pagué": se confirma el monto real antes de marcarlo (descuenta del fondo con ese valor)
      const li = b.closest('li'); if (li.querySelector('[data-pagar-panel]')) return;
      const panel = document.createElement('div');
      panel.className = 'w-full mt-2 basis-full'; panel.dataset.pagarPanel = '1';
      panel.innerHTML = `<label class="text-xs">¿Cuánto pagaste en total?<input type="number" inputmode="decimal" min="0" step="any" class="${C} mt-1" value="${esc(b.dataset.monto || '')}" data-pagar-monto></label>
        <div class="grid grid-cols-2 gap-2 mt-2"><button type="button" class="boton" data-pagar-si>Ya pagué</button><button type="button" class="boton-claro" data-pagar-no>Cancelar</button></div>`;
      li.appendChild(panel); li.classList.add('flex-wrap');
      panel.querySelector('[data-pagar-no]').onclick = () => panel.remove();
      panel.querySelector('[data-pagar-si]').onclick = async (ev) => {
        ev.target.disabled = true;
        try { await post('/api/hecho', { id: +b.dataset.hecho, ocurrencia: b.dataset.ocurrencia || '', monto: panel.querySelector('[data-pagar-monto]').value || null }); avisoDespues('Marcado como pagado', { id: +b.dataset.hecho, ocurrencia: b.dataset.ocurrencia || '' }); location.reload(); }
        catch (err) { ev.target.disabled = false; alerta(err.message); }
      };
      panel.querySelector('[data-pagar-monto]').focus();
      return;
    }
    b.disabled = true;
    try {
      await post('/api/hecho', { id: +b.dataset.hecho, ocurrencia: b.dataset.ocurrencia || '', deshacer: !!b.dataset.deshacer });
      avisoDespues(b.dataset.deshacer ? 'Lo desmarqué' : 'Hecho ✓', b.dataset.deshacer ? null : { id: +b.dataset.hecho, ocurrencia: b.dataset.ocurrencia || '' });
      location.reload();
    }
    catch (err) { b.disabled = false; alerta(err.message); }
  });

  function alerta(texto) {
    const d = document.createElement('div');
    d.className = 'fixed z-50 bottom-20 lg:bottom-6 left-1/2 -translate-x-1/2 px-4 py-3 text-sm text-white rounded-lg shadow-lg bg-primary-600';
    d.textContent = texto; document.body.appendChild(d); setTimeout(() => d.remove(), 4200);
  }
  window.ceoAlerta = alerta;

  // ---------- Aviso breve con «Deshacer» (snackbar) ----------
  // ceoAviso('Listo', { deshacer: async () => {...} }) lo muestra ~6 s abajo y se va solo. Va dentro de #avisoSnack (absolute, no fixed).
  let avisoT = null;
  function ceoAviso(texto, o) {
    o = o || {};
    const caja = $('avisoSnack');
    if (!caja) { alerta(texto); return; }
    clearTimeout(avisoT);
    caja.textContent = '';
    const el = document.createElement('div'); el.className = 'snack';
    const t = document.createElement('span'); t.textContent = texto; el.appendChild(t);
    const cerrar = () => { clearTimeout(avisoT); caja.textContent = ''; document.body.classList.remove('con-aviso'); };
    if (o.deshacer) {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = 'Deshacer';
      b.onclick = async () => { b.disabled = true; try { await o.deshacer(); } catch (err) { b.disabled = false; alerta(err.message); return; } cerrar(); };
      el.appendChild(b);
    }
    caja.appendChild(el); document.body.classList.add('con-aviso');
    avisoT = setTimeout(cerrar, o.ms || 7000);
  }
  window.ceoAviso = ceoAviso;
  // Para las acciones que recargan la página: el aviso se guarda y sale al cargar la siguiente.
  function avisoDespues(texto, deshacer) { try { sessionStorage.setItem('aviso', JSON.stringify({ texto, deshacer, t: Date.now() })); } catch (_) {} }
  async function deshacerHecho(d) { await post('/api/hecho', Object.assign({ deshacer: true }, d)); location.reload(); }
  (function avisoPendiente() {
    if ($('fab')) document.body.classList.add('con-fab');
    // «+» de Mis finanzas: abre/cierra el menú (Nuevo pago, Nuevo fondo, Nueva lista)
    const fabMenu = $('fabMenu'), fabBtn = $('fab');
    if (fabMenu && fabBtn && fabBtn.tagName === 'BUTTON') {
      const alternar = (abrir) => { fabMenu.hidden = !abrir; fabBtn.setAttribute('aria-expanded', abrir ? 'true' : 'false'); fabBtn.classList.toggle('fab-abierto', abrir); };
      fabBtn.addEventListener('click', (e) => { e.stopPropagation(); alternar(fabMenu.hidden); });
      document.addEventListener('click', (e) => { if (!fabMenu.hidden && !fabMenu.contains(e.target)) alternar(false); });
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') alternar(false); });
    }
    let a = null;
    try { a = JSON.parse(sessionStorage.getItem('aviso') || 'null'); sessionStorage.removeItem('aviso'); } catch (_) {}
    if (a && Date.now() - a.t < 20000) ceoAviso(a.texto, a.deshacer ? { deshacer: () => deshacerHecho(a.deshacer) } : {});
    // Borrar un pendiente o gasto: el servidor deja «Borrado» con «Deshacer» (lo guarda para devolverlo).
    const del = document.querySelector('[data-aviso-deshacer]');
    if (del) ceoAviso(del.dataset.avisoDeshacer, { deshacer: async () => { await post('/api/registro/restaurar', {}); location.reload(); } });
  })();

  // ---------- Guía para instalar la app y activar avisos ----------
  (function () {
    const g = $('guiaInstalar'); if (!g) return;
    const ua = navigator.userAgent;
    const ios = /iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1);
    const android = /android/i.test(ua);
    const instalada = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone;
    g.dataset.es = ios ? 'ios' : (android ? 'android' : 'otro');
    const inicio = g.dataset.modo === 'inicio';
    let oculta = false; try { oculta = localStorage.getItem('guiaOculta') === '1'; } catch (_) {}
    if (instalada) {
      try { localStorage.setItem('guiaOculta', '1'); } catch (_) {}
      if (inicio) return;
      $('guiaYa').classList.remove('hidden'); $('guiaPasos').classList.add('hidden');
    } else if (inicio && oculta) return;
    g.classList.remove('hidden');
    const cerrar = $('guiaCerrar');
    if (cerrar) cerrar.addEventListener('click', () => { try { localStorage.setItem('guiaOculta', '1'); } catch (_) {} g.classList.add('hidden'); });
    let evento = null; const btn = $('guiaInstalarBtn');
    window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); evento = e; if (btn) btn.classList.remove('hidden'); });
    if (btn) btn.addEventListener('click', async () => { if (!evento) return; evento.prompt(); try { await evento.userChoice; } catch (_) {} evento = null; btn.classList.add('hidden'); });
    window.addEventListener('appinstalled', () => { g.classList.add('hidden'); fetch(P + '/api/evento', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrf(), 'Content-Type': 'application/json' }, body: JSON.stringify({ nombre: 'instalacion' }) }).catch(() => {}); });
  })();

  // ---------- Service worker y avisos ----------
  if ('serviceWorker' in navigator) navigator.serviceWorker.register(P + '/sw.js', { scope: P + '/' }).catch(() => {});
  const b64aU8 = (s) => { const p = '='.repeat((4 - (s.length % 4)) % 4); const r = atob((s + p).replace(/-/g, '+').replace(/_/g, '/')); return Uint8Array.from([...r].map((c) => c.charCodeAt(0))); };
  async function activarAvisos() {
    const estado = $('estadoAvisos');
    const esIOS = /iphone|ipad|ipod/i.test(navigator.userAgent);
    const instalada = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone;
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
      estado.textContent = esIOS && !instalada ? 'En iPhone primero agrégala a la pantalla de inicio: Compartir → "Agregar a inicio". Después abre MiAliada desde ese ícono y toca este botón.' : 'Este navegador no permite avisos. Prueba con Chrome o Safari actualizado.';
      return;
    }
    try {
      const permiso = await Notification.requestPermission();
      if (permiso !== 'granted') { estado.textContent = 'No diste permiso para los avisos. Puedes activarlo en los ajustes del navegador.'; return; }
      const reg = await navigator.serviceWorker.register(P + '/sw.js', { scope: P + '/' });
      await navigator.serviceWorker.ready;
      const { llave } = await fetch(P + '/api/vapid').then((r) => r.json());
      let sub = await reg.pushManager.getSubscription();
      if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64aU8(llave) });
      await post('/api/suscripcion', { suscripcion: sub.toJSON() });
      await post('/api/probar-aviso', {});
      estado.textContent = 'Listo: los avisos quedaron activos en este dispositivo. Te mandé uno de prueba.';
      botonAvisos.classList.add('hidden');
      setTimeout(() => { const t = $('tarjetaAvisos'); if (t) t.classList.add('hidden'); }, 5000);
    } catch (err) { estado.textContent = 'No se pudieron activar los avisos: ' + (err.message || err); }
  }
  const botonAvisos = $('activarAvisos');
  if (botonAvisos) botonAvisos.addEventListener('click', activarAvisos);
  // La tarjeta de avisos solo aparece si ESTE dispositivo todavía no los tiene activos.
  (async () => {
    const tarjeta = $('tarjetaAvisos'); if (!tarjeta) return;
    if (/iphone|ipad|ipod/i.test(navigator.userAgent) && !(window.matchMedia('(display-mode: standalone)').matches || navigator.standalone)) return;
    try {
      if ('serviceWorker' in navigator && 'PushManager' in window && window.Notification && Notification.permission === 'granted') {
        const reg = await navigator.serviceWorker.getRegistration(P + '/');
        const sub = reg && await reg.pushManager.getSubscription();
        if (sub) { post('/api/suscripcion', { suscripcion: sub.toJSON() }).catch(() => {}); return; }
      }
    } catch (_) {}
    tarjeta.classList.remove('hidden');
  })();

  // ---------- Aviso "faltan cosas por configurar" (punto en Ajustes / Más) ----------
  (async function () {
    const puntos = document.querySelectorAll('[data-punto-falta]'), pildoras = document.querySelectorAll('[data-pildora-falta]');
    const banner = $('avisoFalta');
    if (!puntos.length && !banner) return;
    const ua = navigator.userAgent;
    const ios = /iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1);
    const movil = ios || /android/i.test(ua);
    const instalada = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone;
    const faltan = [];
    if (movil && !instalada) faltan.push(['instalar', 'Instalar MiAliada en tu celular', '#guiaInstalar']);
    try {
      const hayPush = 'serviceWorker' in navigator && 'PushManager' in window && window.Notification;
      if (ios && !instalada) faltan.push(['avisos', 'Activar los avisos', '#tarjetaAvisosAjustes']);
      else if (hayPush && Notification.permission !== 'denied') {
        let sub = null;
        if (Notification.permission === 'granted') { const reg = await navigator.serviceWorker.getRegistration(P + '/'); sub = reg && await reg.pushManager.getSubscription(); }
        if (!sub) faltan.push(['avisos', 'Activar los avisos', '#tarjetaAvisosAjustes']);
      }
    } catch (_) {}
    if (document.body.dataset.sinCal === '1') faltan.push(['calendarios', 'Conectar tu calendario', '#calendarios']);
    const firma = faltan.map((f) => f[0]).join(',');
    let oculto = ''; try { oculto = localStorage.getItem('faltaOculto') || ''; } catch (_) {}
    const ver = !!firma && firma !== oculto;
    puntos.forEach((p) => { p.hidden = !ver; });
    pildoras.forEach((p) => { p.hidden = !ver; });
    document.querySelectorAll('a[href$="/ajustes/"], button[data-hoja-abrir]').forEach((el) => {
      if (el.querySelector('[data-punto-falta]')) { if (ver) el.setAttribute('aria-label', (el.textContent || '').trim().replace(/\s+/g, ' ') + ': faltan cosas por configurar'); }
    });
    if (banner) {
      if (!firma) { banner.hidden = true; return; }
      banner.hidden = false;
      $('avisoFaltaLista').innerHTML = faltan.map((f) => `<li><a href="${f[2]}">${f[1]}</a></li>`).join('');
      $('avisoFaltaCerrar').addEventListener('click', () => { try { localStorage.setItem('faltaOculto', firma); } catch (_) {} banner.hidden = true; puntos.forEach((p) => { p.hidden = true; }); pildoras.forEach((p) => { p.hidden = true; }); });
    }
  })();

  function achicarFoto(archivo) {
    return new Promise((ok) => {
      const img = new Image(), url = URL.createObjectURL(archivo);
      img.onload = () => {
        const max = 1600, k = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement('canvas'); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
        c.getContext('2d').drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
        c.toBlob((b) => ok(b || archivo), 'image/jpeg', 0.85);
      };
      img.onerror = () => { URL.revokeObjectURL(url); ok(archivo); };
      img.src = url;
    });
  }

  // ---------- "Recuérdame este restaurante": captura de Instagram → nombre, dirección y link → Descubrimientos ----------
  const capLugar = $('capLugar');
  const CATS = [['restaurante', 'Restaurante'], ['viaje', 'Viaje o lugar'], ['evento', 'Evento'], ['compra', 'Compra'], ['otro', 'Otro']];
  function pedirCaptura() { if (capLugar) { capLugar.value = ''; capLugar.click(); } }
  window.ceoPedirCaptura = pedirCaptura;
  // #resultado vive dentro de #vistaChat, que está oculta hasta que se abre el chat: hay que mostrarla o la tarjeta del lugar queda invisible.
  function cajaLugar() {
    const b = $('lugarBorrador'); if (b) return b;
    const vc = $('vistaChat'), vi = $('vistaInicio');
    if (vc) {
      if (vi) vi.classList.add('hidden');
      vc.classList.remove('hidden');
      document.querySelectorAll('[data-solo-chat]').forEach((e) => e.classList.remove('hidden'));
      document.querySelectorAll('[data-solo-inicio]').forEach((e) => e.classList.add('hidden'));
    }
    return $('resultado');
  }
  function pintarLugar(html) { const c = cajaLugar(); c.innerHTML = html; c.classList.remove('hidden'); c.scrollIntoView({ behavior: 'smooth', block: 'start' }); return c; }
  async function lugarDesdeFoto(archivo) {
    pintarLugar(`<div class="p-5 flex items-center gap-3 text-sm text-gray-500"><span class="onda text-primary-700"><span></span><span></span><span></span></span> Mirando la captura…</div>`);
    let foto = archivo; try { foto = await achicarFoto(archivo); } catch (_) {}
    let j = {}, ok = false;
    try {
      const r = await fetch(P + '/api/lugar', { method: 'POST', body: foto, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf(), 'Content-Type': foto.type || 'image/jpeg' } });
      j = await r.json().catch(() => ({})); ok = r.ok;
    } catch (_) { j = { error: 'Se cortó la conexión. Intenta otra vez.' }; }
    if (!ok) { const c = pintarLugar(`<div class="p-5"><p class="mb-3">${esc(j.error || 'No pude leer la captura.')}</p><button type="button" class="boton" data-otra>Probar con otra</button></div>`); c.querySelector('[data-otra]').onclick = pedirCaptura; return; }
    const l = j.lugar, campo = (n, t, v, tipo = 'text') => `<div><label class="block mb-1 text-xs font-medium text-gray-500">${t}</label><input name="${n}" type="${tipo}" value="${esc(v)}" class="bg-gray-50 border border-gray-300 text-gray-900 text-sm rounded-lg block w-full p-2.5 dark:bg-gray-700 dark:border-gray-600 dark:text-white"></div>`;
    const c = pintarLugar(`<form class="p-5 space-y-3" data-lugar>
      <p class="text-xs font-semibold tracking-wide uppercase text-plata-600">Esto entendí</p>
      ${campo('nombre', 'Nombre', l.nombre)}
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">${campo('direccion', 'Dirección', l.direccion)}${campo('ciudad', 'Ciudad', l.ciudad)}</div>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">${campo('instagram', 'Instagram', l.instagram)}${campo('web', 'Página o link', l.web)}</div>
      <div><label class="block mb-1 text-xs font-medium text-gray-500">Qué es</label><select name="categoria" class="bg-gray-50 border border-gray-300 text-gray-900 text-sm rounded-lg block w-full p-2.5 dark:bg-gray-700 dark:border-gray-600 dark:text-white">${CATS.map(([v, t]) => `<option value="${v}"${v === l.categoria ? ' selected' : ''}>${t}</option>`).join('')}</select></div>
      ${l.resumen ? `<p class="text-sm text-gray-600 dark:text-gray-300">${esc(l.resumen)}</p>` : ''}
      ${campo('recordar_fecha', '¿Te lo recuerdo? Escoge el día (opcional)', '', 'date')}
      <input type="hidden" name="resumen" value="${esc(l.resumen)}"><input type="hidden" name="telefono" value="${esc(l.telefono)}">
      <div class="flex flex-wrap gap-2"><button class="boton">Sí, guardar</button><button type="button" class="boton-claro" data-cancelar>Cancelar</button></div></form>`);
    c.querySelector('[data-cancelar]').onclick = () => c.classList.add('hidden');
    c.querySelector('[data-lugar]').onsubmit = async (e) => {
      e.preventDefault();
      const datos = Object.fromEntries(new FormData(e.target).entries());
      try {
        const r = await post('/api/lugar/guardar', datos);
        pintarLugar(`<div class="p-5"><p class="font-medium">Listo, guardé ${esc(r.titulo)} en tus hallazgos${r.registro ? ' y te lo recuerdo ese día' : ''}.</p><a class="inline-block mt-3 boton-claro" href="${P}/descubrimientos/">Ver hallazgos</a></div>`);
      } catch (err) { alerta(err.message); }
    };
  }
  if (capLugar) {
    capLugar.addEventListener('change', (e) => { const f = e.target.files && e.target.files[0]; if (f) lugarDesdeFoto(f); });
    document.querySelectorAll('[data-captura-lugar]').forEach((b) => b.addEventListener('click', pedirCaptura));
  }

  // ---------- Mi asistente ----------
  const form = $('asistente');
  if (!form) return;
  const campo = $('frase'), resultado = $('resultado');
  let porVoz = false;
  // Con texto escrito, en vez del micrófono sale un botón verde «Enviar» (antes solo estaba el micrófono y no se sabía cómo mandar).
  const botonEnviar = $('enviarTexto'), botonMic = $('microfono');
  function refrescarEnviar() { if (!botonEnviar || !botonMic) return; const hay = !!campo.value.trim(); botonEnviar.hidden = !hay; botonMic.hidden = hay; }
  const valorOriginal = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  Object.defineProperty(campo, 'value', { configurable: true, get() { return valorOriginal.get.call(this); }, set(v) { valorOriginal.set.call(this, v); refrescarEnviar(); } });
  campo.addEventListener('input', refrescarEnviar);

  document.querySelectorAll('[data-ejemplo]').forEach((b) => b.addEventListener('click', () => { campo.value = b.dataset.ejemplo; porVoz = false; enviar(); }));
  form.addEventListener('submit', (e) => { e.preventDefault(); porVoz = false; enviar(); });

  // Habla y devuelve una promesa que se cumple cuando termina (o a los 6 s como máximo).
  function decir(texto) {
    if (!porVoz || !('speechSynthesis' in window)) return Promise.resolve();
    return new Promise((listo) => {
      const fin = setTimeout(listo, 6000);
      try {
        speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(texto); u.lang = 'es-CO'; u.rate = 1.02;
        u.onend = u.onerror = () => { clearTimeout(fin); listo(); };
        speechSynthesis.speak(u);
      } catch (_) { clearTimeout(fin); listo(); }
    });
  }

  // Ejemplos de cómo hablarle en esta pantalla: se ven en la barra, rotan despacio y, si da Enter con la barra vacía, se usa el que está a la vista.
  const ejemplos = (campo.dataset.ejemplos || '').split('|').map((x) => x.trim()).filter(Boolean);
  let ejIdx = 0;
  const ejemploVisible = () => (ejemplos.length ? ejemplos[ejIdx % ejemplos.length] : '');
  const pintarEjemplo = () => { if (ejemplos.length) campo.placeholder = 'Ej: ' + ejemploVisible(); };
  pintarEjemplo();
  if (ejemplos.length > 1 && !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)) {
    setInterval(() => { if (!campo.value && document.activeElement !== campo && !document.hidden) { ejIdx++; pintarEjemplo(); } }, 7000);
  }

  // Lo que la persona dijo o escribió, para mostrarlo en «Entendí esto» y poder corregirlo antes de ejecutar
  let textoOriginal = '';
  const escuche = () => textoOriginal ? `<p class="mb-3 text-sm text-gray-600 dark:text-gray-300">Escuché: <b>«${esc(textoOriginal)}»</b> · <button type="button" class="font-medium underline text-primary-700 dark:text-primary-300" data-reescribir>Cambiar lo que dije</button></p>` : '';
  const cablearEscuche = () => {
    const b = resultado.querySelector('[data-reescribir]'); if (!b) return;
    b.onclick = () => { resultado.classList.add('hidden'); campo.value = textoOriginal; campo.focus(); };
  };
  async function enviar() {
    let texto = campo.value.trim();
    let usoEjemplo = false;
    if (!texto && ejemplos.length) { texto = ejemploVisible(); usoEjemplo = true; }
    if (!texto) { campo.focus(); return; }
    textoOriginal = texto;
    decirUsuario(texto); modoChat(true); campo.value = '';
    if (usoEjemplo && burbuja) { const n = document.createElement('small'); n.className = 'block mt-1 text-xs opacity-80'; n.textContent = 'Ejemplo de la barra. No se guarda nada sin tu «Sí, hazlo».'; burbuja.appendChild(n); }
    if (capLugar && !/https?:\/\/|www\./i.test(texto) && /(recu[eé]rda(me)?|gu[aá]rda(me)?|anota)\s+(este|esta|ese|esa)\s+(restaurante|lugar|sitio|bar|caf[eé]|hotel|tienda|plan|evento|sitio)/i.test(texto)) {
      campo.value = '';
      mostrar(`<div class="p-5"><p class="mb-3">Súbeme la captura de pantalla (de Instagram, Maps o la página) y yo saco el nombre, la dirección y el link.</p><button type="button" class="boton" data-subir>Subir la captura</button></div>`);
      resultado.querySelector('[data-subir]').onclick = pedirCaptura;
      decir('Súbeme la captura de pantalla y yo saco el nombre y la dirección.');
      return;
    }
    if (/^(l[eé]e(me|lo)|l[eé]ame|me lees?|lee(r)? esto|l[eé]eme (esto|la|el|este|esta))/i.test(texto) && camLeer) {
      campo.value = '';
      mostrar(`<div class="p-5"><p class="mb-3">Tómale una foto a lo que quieres que te lea.</p><button type="button" class="boton" data-otra-foto>Tomar la foto</button></div>`);
      resultado.querySelector('[data-otra-foto]').onclick = abrirCamara;
    const aa = resultado.querySelector('[data-a-archivo]');
    if (aa) aa.onclick = () => { try { speechSynthesis.cancel(); } catch (_) {} const f = fotoActual; tarjetaArchivo(f, { encabezado: '<p class="text-xl font-extrabold">Guardar la foto en Mi archivo</p>', titulo: titulo === 'Esto dice' ? '' : titulo, categoria: 'documentos', extra: '<button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-volver-lectura>Volver</button>' }).querySelector('[data-volver-lectura]').onclick = () => pintarLectura(titulo, texto, lista, null); };
      decir('Tómale una foto a lo que quieres que te lea.');
      return;
    }
    mostrar(`<div class="p-5 flex items-center gap-3 text-sm text-gray-500"><span class="onda text-primary-700"><span></span><span></span><span></span></span> Entendiendo…</div>`);
    try {
      const r = await post('/api/entender', { texto, canal: porVoz ? 'voz' : 'texto', pista: document.body.dataset.pista || '' });
      if (r.accion === 'crear') pintarBorradores(r.borradores, r);
      else if (r.accion === 'editar') pintarCambio(r);
      else if (r.accion === 'lista') pintarLista(r);
      else if (r.accion === 'viaje') pintarViaje(r);
      else if (r.accion === 'fondo') pintarFondo(r);
      else if (r.accion === 'menu') pintarMenu(r, texto);
      else if (r.ruido) pintarRuido(r);
      else pintarRespuesta(r);
    } catch (err) { mostrar(`<div class="p-5 text-sm text-red-700">${esc(err.message)}</div>`); }
  }

  // Cambiar algo guardado, por voz: siempre se confirma aquí antes de tocarlo
  function pintarCambio(r) {
    decir(r.respuesta);
    const varios = r.candidatos.length > 1;
    const lista = r.candidatos.map((c, i) => `<label class="flex items-start gap-3 p-3 border border-plata-200 rounded-xl cursor-pointer dark:border-gray-700 has-[:checked]:border-primary-700 has-[:checked]:bg-primary-50 dark:has-[:checked]:bg-gray-700">
        <input type="radio" name="candidato" value="${i}" class="mt-1 ${varios ? '' : 'hidden'}" ${i === 0 ? 'checked' : ''}>
        <span class="text-sm"><b>${esc(c.titulo)}</b><br><span class="text-gray-500">${esc(c.cuando)}${c.repite ? ' · ' + esc(c.repite) : ''}</span></span></label>`).join('');
    const verbo = { cancelar: 'Sí, cancelar', mover: 'Sí, cambiar', hecho: 'Sí, ya está hecho' }[r.cambio];
    mostrar(`<div class="p-5 border-l-4 border-dorado">
      <div class="mb-2">${sello('cambio')}</div>
      <div class="flex items-center gap-3 mb-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg" alt=""><h3 class="text-lg font-bold">Entendí: ${esc(r.respuesta)}</h3></div>
      ${escuche()}
      <div class="space-y-2">${lista}</div>
      <div class="${BOTONES}" id="botonesCambio">
        <button type="button" class="${r.cambio === 'cancelar' ? 'boton-peligro' : 'boton'}" data-aplicar>${verbo}</button>
        <button type="button" class="hidden boton-peligro" data-aplicar data-todas>Cancelar todas las veces</button>
        <button type="button" class="boton-claro" data-no>No</button>
      </div></div>`);
    cablearEscuche();
    const elegido = () => r.candidatos[+(resultado.querySelector('[name=candidato]:checked') || { value: 0 }).value];
    const todas = resultado.querySelector('[data-todas]');
    const revisar = () => { const c = elegido(); todas.classList.toggle('hidden', !(r.cambio === 'cancelar' && c.repite)); resultado.querySelector('[data-aplicar]').textContent = (r.cambio === 'cancelar' && c.repite) ? 'Solo esta vez' : verbo; };
    resultado.querySelectorAll('[name=candidato]').forEach((x) => x.addEventListener('change', revisar)); revisar();
    resultado.querySelector('[data-no]').onclick = () => { resultado.classList.add('hidden'); campo.value = ''; };
    resultado.querySelectorAll('[data-aplicar]').forEach((b) => b.addEventListener('click', async () => {
      const c = elegido();
      b.disabled = true;
      try {
        const j = await post('/api/editar', { id: c.id, ocurrencia: c.ocurrencia, cambio: r.cambio, nueva_fecha: r.nueva_fecha, nueva_hora: r.nueva_hora,
          todas: b.hasAttribute('data-todas'), frase_id: r.frase_id });
        mostrar(`<div class="p-5 flex items-center gap-3"><span class="flex items-center justify-center w-8 h-8 rounded-full bg-primary-600 text-white"><svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="3"><path d="M5 13l4 4L19 7"/></svg></span><p class="font-medium">${esc(j.respuesta)}</p></div>`);
        campo.value = '';
        await Promise.all([decir(j.respuesta), new Promise((ok) => setTimeout(ok, 1500))]);
        location.reload();
      } catch (err) { b.disabled = false; alerta(err.message); }
    }));
  }

  // Con letra grande la respuesta queda fuera de la pantalla: se baja sola hasta ella (y los botones quedan pegados abajo).
  // Vista de chat: el saludo y los botones se esconden y quedan las burbujas (tuya a la derecha, la asistente a la izquierda).
  const vistaInicio = $('vistaInicio'), vistaChat = $('vistaChat'), burbuja = $('burbujaUsuario');
  function modoChat(on) {
    if (!vistaChat) return;
    vistaInicio.classList.toggle('hidden', on); vistaChat.classList.toggle('hidden', !on);
    document.querySelectorAll('[data-solo-chat]').forEach((e) => e.classList.toggle('hidden', !on));
    document.querySelectorAll('[data-solo-inicio]').forEach((e) => e.classList.toggle('hidden', on));
    if (!on) { burbuja.textContent = ''; burbuja.classList.add('hidden'); const m = $('main-content'); if (m) m.scrollTop = 0; }
  }
  function decirUsuario(t) { if (!burbuja) return; burbuja.textContent = t; burbuja.classList.remove('hidden'); }
  // En las pantallas que no son el inicio, la flecha de atrás primero cierra el chat y solo después regresa.
  document.addEventListener('click', (e) => {
    const a = e.target.closest('#volverPagina');
    if (a && vistaChat && !vistaChat.classList.contains('hidden')) { e.preventDefault(); e.stopImmediatePropagation(); try { speechSynthesis.cancel(); } catch (_) {} resultado.classList.add('hidden'); }
  }, true);
  if (vistaChat) {
    new MutationObserver(() => { if (resultado.classList.contains('hidden')) modoChat(false); }).observe(resultado, { attributes: true, attributeFilter: ['class'] });
    document.querySelectorAll('[data-volver-chat]').forEach((b) => b.addEventListener('click', () => { try { speechSynthesis.cancel(); } catch (_) {} resultado.classList.add('hidden'); }));
  }
  function mostrar(html) {
    modoChat(true);
    resultado.innerHTML = html; resultado.classList.remove('hidden');
    const ancla = (burbuja && !burbuja.classList.contains('hidden')) ? burbuja : resultado;
    requestAnimationFrame(() => { try { ancla.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (_) { ancla.scrollIntoView(); } });
  }

  // Tres tipos de resultado que se ven distintos: lo que se GUARDA, lo que se CAMBIA y lo que solo se RESPONDE.
  const sello = (tipo, extra) => ({
    lista: `<span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-amber-100 text-amber-900">Para tu lista de compras</span>`,
    guardar: `<span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-amber-100 text-amber-900">Para guardar en tu agenda</span>`,
    cambio: `<span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-red-100 text-red-800">Cambio en tu agenda</span>`,
    agenda: `<span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-primary-100 text-primary-800">De tu agenda</span>`,
    gastos: `<span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-amber-100 text-amber-900">Tus gastos</span>`,
    saber: `<span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-emerald-100 text-emerald-800">Respuesta${extra ? ' · ' + esc(extra) : ''}</span>`,
  }[tipo]);
  const BOTONES = 'flex flex-wrap items-center gap-2 pt-3 mt-4 border-t border-plata-200 dark:border-gray-700';

  // Mucho ruido en el dictado: no hay tarjeta de guardar, solo se pide escribirlo
  function pintarRuido(r) {
    decir(r.respuesta);
    mostrar(`<div class="p-5 border-l-4 border-amber-500"><div class="flex gap-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg shrink-0" alt=""><p class="text-base">${esc(r.respuesta)}</p></div>
      <div class="mt-3 text-right"><button type="button" class="text-sm text-gray-500 hover:underline" data-cerrar>Cerrar</button></div></div>`);
    resultado.querySelector('[data-cerrar]').onclick = () => { resultado.classList.add('hidden'); campo.value = ''; campo.focus(); };
    campo.value = '';
    campo.focus();
  }

  function pintarRespuesta(r) {
    decir(r.respuesta || '');
    const items = (r.items || []).map((x) => `<li class="flex items-center justify-between gap-3 py-2"><span class="text-sm"><b>${esc(x.titulo)}</b><br><span class="text-xs text-gray-500">${esc(x.fecha_texto)}${x.hora_texto ? ' · ' + esc(x.hora_texto) : ''}${x.repite ? ' · ' + esc(x.repite) : ''}</span></span>${x.monto_texto ? `<span class="text-sm font-semibold">${esc(x.monto_texto)}</span>` : ''}</li>`).join('');
    const enlaces = (r.enlaces || []).map((e) => `<a href="${esc(e.url)}" target="_blank" rel="noopener" class="flex items-center gap-3 p-2 rounded-lg hover:bg-plata-100 dark:hover:bg-gray-700">${e.imagen ? `<img src="${esc(e.imagen)}" class="w-12 h-12 object-cover rounded" alt="">` : ''}<span class="text-sm">${esc(e.titulo)}<br><span class="text-xs text-gray-500">${esc(e.sitio || '')}</span></span></a>`).join('');
    // Gastos: cada gasto con su monto y, al final, el total (sumado en el servidor) y el desglose por concepto
    const desglose = (r.desglose || []).map((d) => `<li class="flex items-center justify-between gap-3 py-1 text-sm"><span>${esc(d.emoji)} ${esc(d.nombre)}</span><span class="font-semibold">${esc(d.texto)}</span></li>`).join('');
    const total = r.total ? `<div class="flex items-center justify-between gap-3 pt-3 mt-1 border-t border-plata-200 dark:border-gray-700"><span class="text-base font-bold">${esc(r.total.etiqueta || 'Total')}</span><span class="text-lg font-bold" data-total-gastos>${esc(r.total.texto)}</span></div>${desglose ? `<ul class="mt-2">${desglose}</ul>` : ''}` : '';
    const saber = !!r.conocimiento;
    mostrar(`<div class="p-5 border-l-4 ${saber ? 'border-emerald-500' : 'border-primary-700'}">
      <div class="mb-3">${saber ? sello('saber', r.fuente_texto) : sello(r.sello === 'gastos' ? 'gastos' : 'agenda')}</div>
      <div class="flex gap-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg shrink-0" alt=""><p class="text-base whitespace-pre-line">${esc(r.respuesta)}</p></div>
      ${items ? `<ul class="mt-3 divide-y divide-plata-200 dark:divide-gray-700">${items}</ul>` : ''}${total}${enlaces ? `<div class="mt-3 space-y-1">${enlaces}</div>` : ''}
      ${r.fuente_texto ? `<p class="mt-2 text-xs text-plata-600">Fuente: ${esc(r.fuente_texto)}</p>` : ''}
      <div class="mt-3 text-right"><button type="button" class="text-sm text-gray-500 hover:underline" data-cerrar>Cerrar</button></div></div>`);
    resultado.querySelector('[data-cerrar]').onclick = () => { resultado.classList.add('hidden'); campo.value = ''; };
  }

  const TIPOS = [['cita', 'Cita'], ['tarea', 'Tarea'], ['pago', 'Pago'], ['cumpleanos', 'Cumpleaños'], ['medicamento', 'Medicamento'], ['dato', 'Dato para recordar'], ['enlace', 'Hallazgo (enlace)'], ['contacto', 'Contacto rápido']];
  const REPETIR = [['', 'No se repite'], ['FREQ=DAILY', 'Todos los días'], ['FREQ=WEEKLY', 'Cada semana'], ['FREQ=WEEKLY;INTERVAL=2', 'Cada quince días'], ['FREQ=MONTHLY', 'Cada mes'], ['FREQ=YEARLY', 'Cada año']];
  const AVISOS = [[0, 'A la hora'], [15, '15 min antes'], [30, '30 min antes'], [60, '1 hora antes'], [120, '2 horas antes'], [1440, '1 día antes'], [2880, '2 días antes'], [10080, '1 semana antes']];
  const ETIQUETA = { cita: 'bg-primary-100 text-primary-800', pago: 'bg-amber-100 text-amber-800', cumpleanos: 'bg-pink-100 text-pink-800', medicamento: 'bg-emerald-100 text-emerald-800', tarea: 'bg-plata-200 text-gray-800', dato: 'bg-plata-200 text-gray-800', enlace: 'bg-primary-100 text-primary-800', contacto: 'bg-amber-100 text-amber-900' };
  const opciones = (lista, valor, extra) => {
    const l = lista.slice(); if (extra && !l.some(([v]) => String(v) === String(extra[0]))) l.push(extra);
    return l.map(([v, t]) => `<option value="${esc(v)}" ${String(v) === String(valor ?? '') ? 'selected' : ''}>${esc(t)}</option>`).join('');
  };
  const C = 'bg-gray-50 border border-gray-300 text-gray-900 text-sm rounded-lg focus:ring-primary-500 focus:border-primary-500 block w-full p-2 dark:bg-gray-700 dark:border-gray-600 dark:text-white';

  let propuestos = [];
  const hoyISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
  // Botones grandes con horas sugeridas ("en una hora", "esta tarde"…) y, para escribir otra, día y hora.
  function bloqueHora(b, i) {
    const botones = (b.opciones_hora || []).map((o, k) => `<button type="button" class="boton-claro text-left" data-hora-op="${i}:${k}">${esc(o.texto)}</button>`).join('');
    return `<div class="mt-3 space-y-2" data-hora-bloque="${i}">
      ${botones ? `<div class="grid grid-cols-1 gap-2 sm:grid-cols-2">${botones}</div>` : ''}
      <div class="flex flex-wrap items-end gap-2 p-3 border border-plata-200 rounded-xl dark:border-gray-700">
        ${b.pide_dia ? `<label class="text-xs">Día<input type="date" class="${C} mt-1" data-hora-dia value="${esc(hoyISO())}" min="${esc(hoyISO())}"></label>` : ''}
        <label class="text-xs">Otra hora<input type="time" class="${C} mt-1" data-hora-otra></label>
        <button type="button" class="boton" data-hora-usar="${i}">Usar</button>
      </div>
      ${b.pide_dia ? `<button type="button" class="text-sm text-gray-500 underline" data-sin-aviso="${i}">Guardarlo sin aviso, solo en mis pendientes</button>` : ''}
    </div>`;
  }
  function ponerHora(i, fecha, hora, resumen) {
    const p = propuestos[i], caja = resultado.querySelector(`[data-campos="${i}"]`), tarj = resultado.querySelector(`[data-i="${i}"]`);
    caja.querySelector('[name="fecha"]').value = fecha; caja.querySelector('[name="hora"]').value = hora;
    Object.assign(p, { fecha, hora, resumen, pregunta: null, hora_obligatoria: false });
    tarj.querySelector('[data-resumen]').textContent = resumen;
    const q = tarj.querySelector('[data-pregunta]'); if (q) q.remove();
    const bl = tarj.querySelector('[data-hora-bloque]'); if (bl) bl.innerHTML = `<p class="text-sm font-medium text-primary-800 dark:text-primary-200">✓ Te lo recuerdo ${esc(resumen.replace(/^.*?(hoy|mañana|pasado mañana|\w+ \d+ de \w+)/i, '$1'))}. <button type="button" class="underline" data-hora-cambiar="${i}">Cambiar</button></p>`;
  }
  function textoHora(h) { const [hh, mm] = h.split(':').map(Number); return `${hh % 12 || 12}:${String(mm).padStart(2, '0')} ${hh < 12 ? 'a. m.' : 'p. m.'}`; }
  document.addEventListener('click', (e) => {
    const op = e.target.closest('[data-hora-op]');
    if (op) { const [i, k] = op.dataset.horaOp.split(':').map(Number); const o = propuestos[i].opciones_hora[k]; ponerHora(i, o.fecha, o.hora, o.resumen); return; }
    const usar = e.target.closest('[data-hora-usar]');
    if (usar) {
      const i = +usar.dataset.horaUsar, p = propuestos[i], bl = usar.closest('[data-hora-bloque]');
      const hora = bl.querySelector('[data-hora-otra]').value; const dia = bl.querySelector('[data-hora-dia]');
      const fecha = (dia && dia.value) || p.fecha || p.fecha_base || hoyISO();
      if (!hora) { alerta('Escribe la hora (por ejemplo 5:30 p. m.).'); return; }
      const ahora = new Date(), [hh, mm] = hora.split(':').map(Number), [y, m, d] = fecha.split('-').map(Number);
      if (new Date(y, m - 1, d, hh, mm) <= ahora) { alerta('Esa hora ya pasó. Elige otra o un día más adelante.'); return; }
      const cuando = fecha === hoyISO() ? 'hoy' : new Date(y, m - 1, d).toLocaleDateString('es-CO', { weekday: 'long', day: 'numeric', month: 'long' });
      ponerHora(i, fecha, hora, `${cuando} · a las ${textoHora(hora)} · te aviso a la hora`); return;
    }
    const sin = e.target.closest('[data-sin-aviso]');
    if (sin) { const i = +sin.dataset.sinAviso, tarj = resultado.querySelector(`[data-i="${i}"]`); propuestos[i].hora_obligatoria = false; propuestos[i].pregunta = null;
      const q = tarj.querySelector('[data-pregunta]'); if (q) q.remove(); tarj.querySelector('[data-hora-bloque]').innerHTML = '<p class="text-sm text-gray-600 dark:text-gray-300">Queda en tus pendientes, sin aviso.</p>'; return; }
    const cambiar = e.target.closest('[data-hora-cambiar]');
    if (cambiar) { const i = +cambiar.dataset.horaCambiar, tarj = resultado.querySelector(`[data-i="${i}"]`), p = propuestos[i]; p.hora_obligatoria = !!p.pide_dia;
      tarj.querySelector('[data-hora-bloque]').outerHTML = bloqueHora(p, i); }
  });

  // «¿Qué es?»: si no supo decidir, se elige el tipo con un botón y se arma el borrador de ese tipo.
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-elegir-tipo]'); if (!b) return;
    const [i, tipo] = b.dataset.elegirTipo.split(':'), p = propuestos[+i];
    b.disabled = true;
    try {
      const r = await post('/api/entender', { texto: p.frase, tipo, frase_id: p.frase_id });
      if (r.accion === 'crear') pintarBorradores(r.borradores, r); else { b.disabled = false; alerta(r.respuesta || 'No pude armar eso.'); }
    } catch (err) { b.disabled = false; alerta(err.message); }
  });

  // Mis finanzas: a cada pago se le ve y se le puede cambiar con un toque el concepto del gasto y el fondo,
  // y si ya se pagó ("Ya lo pagué") o hay que recordarlo ("Recordarme pagarlo")
  function bloqueFinanzas(b, i, ctx) {
    if (b.tipo !== 'pago') return '';
    const conceptos = (ctx.conceptos || []).map((c) => [c.clave, c.nombre]);
    const bolsillos = [['', 'Ninguno (no sale de un fondo)']].concat((ctx.bolsillos || []).map((x) => [x.id, x.nombre]));
    const pagado = b.estado === 'pagado';
    const boton = (v, t) => `<button type="button" class="${(v === 'pagado') === pagado ? 'boton' : 'boton-claro'}" data-estado-pago="${i}:${v}" aria-pressed="${(v === 'pagado') === pagado}">${t}</button>`;
    return `<div class="grid grid-cols-1 gap-2 mt-3 sm:grid-cols-2" data-finanzas="${i}">
      <div class="grid grid-cols-2 gap-2 sm:col-span-2" data-estado="${i}">${boton('pagado', 'Ya lo pagué')}${boton('por_pagar', 'Recordarme pagarlo')}</div>
      <label class="text-xs sm:col-span-2 ${pagado ? 'hidden' : ''}" data-dia-pago>¿Para qué día es el pago?<input type="date" class="${C} mt-1" data-fecha-pago value="${pagado ? '' : esc(b.fecha || '')}"></label>
      <label class="text-xs">Concepto del gasto${b.concepto_dudoso ? ' (no estoy segura, elígelo)' : ''}<select class="${C} mt-1" data-concepto>${opciones(conceptos, b.concepto)}</select></label>
      ${(ctx.bolsillos || []).length ? `<label class="text-sm font-medium sm:col-span-2">¿De qué fondo sale el dinero?<select class="${C} mt-1" data-bolsillo>${opciones(bolsillos, b.bolsillo || '')}</select></label>` : ''}
    </div>`;
  }

  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-estado-pago]'); if (!t) return;
    const [i, v] = t.dataset.estadoPago.split(':'); const p = propuestos[+i]; if (!p) return;
    const caja = t.closest('[data-finanzas]'), pagado = v === 'pagado';
    p.estado = v; p.estado_dudoso = false;
    caja.querySelectorAll('[data-estado-pago]').forEach((x) => { const on = x === t; x.className = on ? 'boton' : 'boton-claro'; x.setAttribute('aria-pressed', on); });
    caja.querySelector('[data-dia-pago]').classList.toggle('hidden', pagado);
    const tarj = t.closest('[data-i]'), q = tarj.querySelector('[data-pregunta]'); if (q) q.remove();
    const res = tarj.querySelector('[data-resumen]');
    if (res) res.textContent = pagado ? 'Pagado' + (p.monto ? ' · ' + p.monto : '') : 'Por pagar · te aviso un día antes';
    if (!pagado && !p.aviso_antes) p.aviso_antes = 1440;
  });

  // Lista de compras por voz ("agrega leche a la lista del mercado"): se confirma antes de guardar
  function pintarLista(r, silencio) {
    if (!silencio) decir(r.respuesta);
    const elegir = r.opciones && r.opciones.length ? `<label class="block mt-3 text-sm font-medium">¿En cuál lista?
        <select class="w-full mt-1 p-3 text-base border border-plata-200 rounded-xl dark:bg-gray-800 dark:border-gray-700" data-lista-elegida>${r.opciones.map((o) => `<option value="${o.id}"${o.id === r.lista.id ? ' selected' : ''}>${esc(o.nombre)}</option>`).join('')}<option value=""${r.lista.id ? '' : ' selected'}>＋ Crear lista nueva «${esc(r.nuevo || r.lista.nombre)}»</option></select></label>` : '';
    const dibujar = () => r.items.map((x, i) => `<li class="flex items-center justify-between gap-3 py-2"><span>${esc(x.nombre)}${x.cantidad ? ` <span class="text-xs text-gray-500">(${esc(x.cantidad)})</span>` : ''}</span><button type="button" class="px-3 py-1 text-lg text-gray-500 rounded-lg hover:bg-plata-100" data-quitar-item="${i}" aria-label="Quitar ${esc(x.nombre)}">✕</button></li>`).join('');
    mostrar(`<div class="p-5">
      <div class="mb-2">${sello('lista')}</div>
      <div class="flex items-center gap-3 mb-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg" alt=""><h3 class="text-lg font-bold">${silencio ? '' : 'Entendí: '}${esc(r.respuesta)}</h3></div>
      ${silencio ? '' : escuche()}
      ${r.revisar ? '<p class="mb-2 text-sm text-amber-700">Separé los productos por palabras. Revisa la lista y toca ✕ en los que sobren.</p>' : ''}
      <ul class="text-base divide-y divide-plata-200" data-items-lista>${dibujar()}</ul>${elegir}
      <div class="${BOTONES}"><button type="button" class="boton" data-lista-si>Sí, hazlo</button><button type="button" class="boton-claro" data-lista-no>No</button></div></div>`);
    cablearEscuche();
    const ul = resultado.querySelector('[data-items-lista]');
    ul.addEventListener('click', (e) => {
      const q = e.target.closest('[data-quitar-item]'); if (!q) return;
      r.items.splice(+q.dataset.quitarItem, 1); r.items_quitados = true; ul.innerHTML = dibujar();
    });
    r.nuevo = r.nuevo || r.lista.nombre;
    const sel = resultado.querySelector('[data-lista-elegida]');
    resultado.querySelector('[data-lista-no]').onclick = () => { if (r.volver) { r.volver(); return; } resultado.classList.add('hidden'); campo.value = ''; };
    const si = resultado.querySelector('[data-lista-si]');
    si.onclick = async () => {
      if (!r.items.length && (r.items_quitados || r.lista.id)) { alerta('Quitaste todos los productos.'); return; }
      si.disabled = true;
      try {
        const idElegida = sel ? (sel.value ? +sel.value : null) : r.lista.id;
        const j = await post('/api/lista', { lista_id: idElegida, nombre: idElegida ? r.lista.nombre : r.nuevo, items: r.items, frase_id: r.frase_id });
        mostrar(`<div class="p-5 flex items-center gap-3"><span class="flex items-center justify-center w-8 h-8 rounded-full bg-primary-600 text-white"><svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="3"><path d="M5 13l4 4L19 7"/></svg></span><p class="font-medium">${esc(j.respuesta)}</p></div>`);
        campo.value = '';
        await Promise.all([decir(j.respuesta), new Promise((ok) => setTimeout(ok, 1500))]);
        location.reload();
      } catch (err) { si.disabled = false; alerta(err.message); }
    };
  }

  // Viaje por voz ("quiero viajar a Cartagena el 20 de diciembre"): se confirma antes de crear
  function pintarViaje(r) {
    decir(r.respuesta);
    mostrar(`<div class="p-5">
      <div class="mb-2"><span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-primary-100 text-primary-800">Para tus viajes</span></div>
      <div class="flex items-center gap-3 mb-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg" alt=""><h3 class="text-lg font-bold">Entendí: ${esc(r.respuesta)}</h3></div>
      ${escuche()}
      <label class="block mt-3 text-sm font-medium">¿Te dejo una lista de papeles y pendientes?
        <select class="w-full mt-1 p-3 text-base border border-plata-200 rounded-xl dark:bg-gray-800 dark:border-gray-700" data-viaje-lista><option value="exterior">Sí, viaje al exterior (pasaporte, visa…)</option><option value="nacional">Sí, viaje en Colombia</option><option value="">No, lo armo yo</option></select></label>
      <div class="${BOTONES}"><button type="button" class="boton" data-viaje-si>Sí, hazlo</button><button type="button" class="boton-claro" data-viaje-no>No</button></div></div>`);
    cablearEscuche();
    resultado.querySelector('[data-viaje-no]').onclick = () => { resultado.classList.add('hidden'); campo.value = ''; };
    const si = resultado.querySelector('[data-viaje-si]');
    si.onclick = async () => {
      si.disabled = true;
      try {
        const j = await post('/api/viaje', { ...r.viaje, sugeridas: resultado.querySelector('[data-viaje-lista]').value, frase_id: r.frase_id });
        mostrar(`<div class="p-5 flex items-center gap-3"><span class="flex items-center justify-center w-8 h-8 rounded-full bg-primary-600 text-white"><svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="3"><path d="M5 13l4 4L19 7"/></svg></span><p class="font-medium">${esc(j.respuesta)}</p></div>`);
        campo.value = '';
        await Promise.all([decir(j.respuesta), new Promise((ok) => setTimeout(ok, 1200))]);
        location.href = j.url;
      } catch (err) { si.disabled = false; alerta(err.message); }
    };
  }

  // Fondo por voz ("crea un fondo llamado regalos con 1 millón"): se confirma antes de crear; si falta el presupuesto, se pide aquí
  function pintarFondo(r) {
    decir(r.respuesta);
    mostrar(`<div class="p-5">
      <div class="mb-2"><span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-primary-100 text-primary-800">Para tus fondos</span></div>
      <div class="flex items-center gap-3 mb-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg" alt=""><h3 class="text-lg font-bold">Entendí: ${esc(r.respuesta)}</h3></div>
      ${escuche()}
      <label class="block mt-3 text-sm font-medium">Presupuesto del fondo
        <input type="text" inputmode="decimal" class="w-full mt-1 p-3 text-base border border-plata-200 rounded-xl dark:bg-gray-800 dark:border-gray-700" data-fondo-monto placeholder="Por ejemplo 1.000.000" value="${esc(r.fondo.presupuesto || '')}"></label>
      <div class="${BOTONES}"><button type="button" class="boton" data-fondo-si>Sí, créalo</button><button type="button" class="boton-claro" data-fondo-no>No</button></div></div>`);
    cablearEscuche();
    resultado.querySelector('[data-fondo-no]').onclick = () => { resultado.classList.add('hidden'); campo.value = ''; };
    const si = resultado.querySelector('[data-fondo-si]'), monto = resultado.querySelector('[data-fondo-monto]');
    si.onclick = async () => {
      if (!monto.value.trim()) { alerta('Escribe el presupuesto del fondo.'); monto.focus(); return; }
      si.disabled = true;
      try {
        const j = await post('/api/fondo', { nombre: r.fondo.nombre, presupuesto: monto.value, frase_id: r.frase_id });
        mostrar(`<div class="p-5 flex items-center gap-3"><span class="flex items-center justify-center w-8 h-8 rounded-full bg-primary-600 text-white"><svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="3"><path d="M5 13l4 4L19 7"/></svg></span><p class="font-medium">${esc(j.respuesta)}</p></div>`);
        campo.value = '';
        await Promise.all([decir(j.respuesta), new Promise((ok) => setTimeout(ok, 1200))]);
        location.href = j.url;
      } catch (err) { si.disabled = false; alerta(err.message); }
    };
  }

  function pintarMenu(r, dicho) {
    decir(r.respuesta);
    mostrar(`<div class="p-5">
      <div class="mb-2"><span class="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-bold tracking-wide uppercase rounded-full bg-primary-100 text-primary-800">Menú semanal</span></div>
      <div class="flex items-center gap-3 mb-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg" alt=""><h3 class="text-lg font-bold">${esc(r.respuesta)}</h3></div>
      ${escuche()}
      <div class="${BOTONES}"><button type="button" class="boton" data-menu-si>Sí, anótalo</button><button type="button" class="boton-claro" data-menu-no>No</button></div></div>`);
    cablearEscuche();
    resultado.querySelector('[data-menu-no]').onclick = () => { resultado.classList.add('hidden'); campo.value = ''; };
    const si = resultado.querySelector('[data-menu-si]');
    si.onclick = async () => {
      si.disabled = true;
      try {
        const j = await post('/api/menu', { ...r.menu, frase_id: r.frase_id, dicho: dicho || '' });
        mostrar(`<div class="p-5 flex items-center gap-3"><span class="flex items-center justify-center w-8 h-8 rounded-full bg-primary-600 text-white"><svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="3"><path d="M5 13l4 4L19 7"/></svg></span><p class="font-medium">${esc(j.respuesta)}</p></div>`);
        campo.value = '';
        await Promise.all([decir(j.respuesta), new Promise((ok) => setTimeout(ok, 900))]);
        location.href = j.url;
      } catch (err) { si.disabled = false; alerta(err.message); }
    };
  }

  function pintarBorradores(bs, ctx = {}) {
    propuestos = JSON.parse(JSON.stringify(bs));
    const salud = bs.some((b) => b.salud);
    const tarjetas = bs.map((b, i) => `
      <div class="p-4 border border-plata-200 rounded-xl dark:border-gray-700" data-i="${i}">
        <div class="flex flex-wrap items-start gap-x-3 gap-y-2">
          <span class="etiqueta ${ETIQUETA[b.tipo] || 'bg-red-100 text-red-800'}">${esc((TIPOS.find(([v]) => v === b.tipo) || [0, '¿Qué es?'])[1])}</span>
          <div class="flex-1 min-w-[9rem]">
            <p class="font-semibold">${esc(b.titulo)}</p>
            <p class="text-sm text-gray-600 dark:text-gray-300" data-resumen>${esc(b.resumen || 'Sin fecha')}</p>
            ${(b.quienes || []).length ? `<p class="mt-1 text-sm text-gray-600 dark:text-gray-300">${b.quienes.map((q) => q.nueva
              ? `<span data-nueva="${i}:${esc(q.nombre)}">${esc(q.nombre)} <span class="text-xs text-plata-600">(la agrego a tus personas · <button type="button" class="underline" data-no-persona>no es una persona</button>)</span></span>`
              : esc(q.nombre)).join(', ')}</p>` : ''}
            ${b.pregunta ? `<p class="mt-1 text-sm font-medium text-amber-700" data-pregunta>${esc(b.pregunta)}</p>` : ''}
            ${b.duplicado ? `<div class="p-3 mt-2 text-sm border rounded-lg border-amber-300 bg-amber-50 text-amber-900" data-duplicado="${i}"><p class="font-medium">Ojo: ya guardaste un pago igual ${esc(b.duplicado.hace)}: «${esc(b.duplicado.titulo)}». ¿Es el mismo?</p>
              <div class="grid grid-cols-2 gap-2 mt-2"><button type="button" class="boton" data-dup="${i}:ya">Sí, ya estaba</button><button type="button" class="boton-claro" data-dup="${i}:otro">No, es otro gasto</button></div></div>` : ''}
            ${bloqueFinanzas(b, i, ctx)}
            ${b.pide_hora ? bloqueHora(b, i) : ''}
            ${!b.tipo && bs.length === 1 ? `<div class="grid grid-cols-2 gap-2 mt-3" data-tipos="${i}">${[['contacto', 'Contacto'], ['tarea', 'Tarea'], ['pago', 'Pago'], ['cita', 'Cita'], ['dato', 'Dato']].map(([v, t]) => `<button type="button" class="boton-claro" data-elegir-tipo="${i}:${v}">${t}</button>`).join('')}</div>` : ''}
            ${(b.dudas || []).map((d) => `<p class="mt-1 text-xs text-gray-500">${esc(d)}</p>`).join('')}
            ${b.tipo === 'cumpleanos' ? `<label class="flex items-start gap-3 mt-3 text-sm cursor-pointer"><input type="checkbox" class="casilla" data-regalo="${i}" checked> <span>Reservar tiempo para buscar el regalo una semana antes</span></label>` : ''}
            ${b.origen === 'ia' ? '<p class="mt-1 text-[0.7rem] text-plata-600">Completado con IA de respaldo</p>' : ''}
          </div>
          <button type="button" class="text-sm font-medium text-primary-700 hover:underline dark:text-primary-300" data-corregir="${i}">Corregir</button>
        </div>
        <div class="hidden grid grid-cols-2 gap-3 mt-4 sm:grid-cols-3" data-campos="${i}">
          ${b.tipo === 'contacto' ? `<label class="col-span-2 sm:col-span-3 text-xs">Nombre<input class="${C} mt-1" name="nombre" value="${esc(b.nombre || '')}" placeholder="Cómo se llama"></label>
          <label class="col-span-2 sm:col-span-3 text-xs">Celular<input class="${C} mt-1" name="telefono" type="tel" inputmode="tel" value="${esc(b.telefono || '')}"></label>
          <label class="col-span-2 sm:col-span-3 text-xs">Nota<input class="${C} mt-1" name="nota" value="${esc(b.nota || '')}"></label>
          <input type="hidden" name="titulo" value="${esc(b.titulo)}"><input type="hidden" name="tipo" value="contacto">
          <input type="hidden" name="fecha" value=""><input type="hidden" name="hora" value=""><input type="hidden" name="repeticion" value=""><input type="hidden" name="aviso_antes" value="0"><input type="hidden" name="monto" value=""><input type="hidden" name="fecha_limite" value="">
          </div><div class="hidden">` : ''}
          <label class="col-span-2 sm:col-span-3 text-xs">Qué es<input class="${C} mt-1" name="titulo" value="${esc(b.titulo)}"></label>
          <label class="text-xs">Tipo<select class="${C} mt-1" name="tipo">${opciones(TIPOS, b.tipo)}</select></label>
          <label class="text-xs">Fecha<input type="date" class="${C} mt-1" name="fecha" value="${esc(b.fecha || '')}"></label>
          <label class="text-xs">Hora<input type="time" class="${C} mt-1" name="hora" value="${esc(b.hora || '')}"></label>
          <label class="text-xs">Repetición<select class="${C} mt-1" name="repeticion">${opciones(REPETIR, b.repeticion || '', b.repeticion ? [b.repeticion, b.resumen.split(' · ')[0]] : null)}</select></label>
          <label class="text-xs">Avisarme<select class="${C} mt-1" name="aviso_antes">${opciones(AVISOS, b.aviso_antes || 0, [b.aviso_antes || 0, (b.aviso_antes || 0) + ' min antes'])}</select></label>
          <label class="text-xs">Monto${b.moneda ? ' (' + esc(b.moneda) + ')' : ''}<input type="number" min="0" step="any" inputmode="decimal" class="${C} mt-1" name="monto" value="${esc(b.monto ?? '')}"></label>
          <label class="text-xs">A más tardar<input type="date" class="${C} mt-1" name="fecha_limite" value="${esc(b.fecha_limite || '')}"></label>
        </div>
      </div>`).join('');
    mostrar(`<div class="p-5">
      <div class="mb-2">${sello('guardar')}</div>
      <div class="flex items-center gap-3 mb-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg" alt=""><h3 class="text-lg font-bold">Entendí esto. ¿Lo hago?</h3></div>
      ${escuche()}
      <div class="p-3 mb-3 text-lg font-semibold rounded-xl bg-primary-50 text-primary-900 dark:bg-gray-700 dark:text-white">${bs.map((b) => esc(b.titulo + (b.resumen ? ', ' + b.resumen.replace(/ · /g, ', ') : ''))).join('<br>')}</div>
      <div class="space-y-3">${tarjetas}</div>
      ${salud ? `<label class="flex items-start gap-3 mt-3 text-sm cursor-pointer text-gray-600 dark:text-gray-300"><input type="checkbox" id="autorizoSalud" class="casilla"> <span>Autorizo a MiAliada a guardar este dato de salud para recordármelo (Ley 1581). No se envía a ninguna IA.</span></label>` : ''}
      <div class="${BOTONES}">
        <button type="button" class="boton" id="guardarBorrador">Sí, hazlo</button>
        <button type="button" class="boton-claro" id="corregirBorrador">Corregir</button>
        <button type="button" class="px-3 py-2 text-sm text-gray-500 hover:underline" id="cancelarBorrador">Cancelar</button>
      </div></div>`);
    decir('Esto entendí: ' + bs.map((b) => b.titulo + (b.resumen ? ', ' + b.resumen.replace(/ · /g, ', ') : '')).join('. ') + (bs.some((b) => b.pregunta) ? '. ' + bs.find((b) => b.pregunta).pregunta : '')
      + (bs.some((b) => b.tipo === 'cumpleanos' && b.fecha && !b.pregunta) ? '. Te aviso una semana antes y te reservo tiempo para buscar el regalo.' : ''));
    resultado.querySelectorAll('[data-corregir]').forEach((b) => b.addEventListener('click', () => { resultado.querySelector(`[data-campos="${b.dataset.corregir}"]`).classList.toggle('hidden'); }));
    $('cancelarBorrador').onclick = () => { resultado.classList.add('hidden'); };
    $('corregirBorrador').onclick = () => {
      const cajas = [...resultado.querySelectorAll('[data-campos]')];
      const abrir = cajas.some((c) => c.classList.contains('hidden'));
      cajas.forEach((c) => c.classList.toggle('hidden', !abrir));
      if (abrir && cajas[0]) cajas[0].scrollIntoView({ block: 'center', behavior: 'smooth' });
    };
    cablearEscuche();
    $('guardarBorrador').onclick = guardar;
  }

  // "No es una persona" (p. ej. una empresa): no se crea en Mi memoria
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-no-persona]'); if (!b) return;
    const caja = b.closest('[data-nueva]'); const [i, nombre] = [caja.dataset.nueva.split(':')[0], caja.dataset.nueva.slice(caja.dataset.nueva.indexOf(':') + 1)];
    const p = propuestos[+i]; if (p) p.nuevas = (p.nuevas || []).filter((n) => n.nombre !== nombre);
    caja.textContent = nombre;
  });

  // Gasto repetido: el mismo monto guardado hace poco. «Sí, ya estaba» descarta la tarjeta; «No, es otro gasto» la deja guardar.
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-dup]'); if (!t) return;
    const [i, v] = t.dataset.dup.split(':'); const p = propuestos[+i]; if (!p) return;
    const tarj = resultado.querySelector(`[data-i="${i}"]`), aviso = t.closest('[data-duplicado]');
    if (v === 'ya') { p.descartado = true; if (tarj) tarj.classList.add('hidden'); }
    else { p.es_otro_gasto = true; if (aviso) aviso.remove(); }
  });

  function leerBorradores() {
    return propuestos.map((p, i) => {
      const caja = resultado.querySelector(`[data-campos="${i}"]`);
      const v = (n) => caja.querySelector(`[name="${n}"]`).value.trim();
      const b = Object.assign({}, p, { titulo: v('titulo') || p.titulo, tipo: v('tipo'), fecha: v('fecha') || null, hora: v('hora') || null, repeticion: v('repeticion') || null,
        aviso_antes: +v('aviso_antes') || 0, monto: v('monto') === '' ? null : +v('monto'), fecha_limite: v('fecha_limite') || null });
      if (b.hora !== p.hora) b.hora_aproximada = false;
      if (b.tipo === 'contacto') { b.nombre = v('nombre'); b.telefono = v('telefono'); b.nota = v('nota'); b.titulo = b.nombre || p.titulo; }
      const fin = resultado.querySelector(`[data-finanzas="${i}"]`);
      if (fin && b.tipo === 'pago') {
        b.estado = p.estado || 'por_pagar';
        if (b.estado === 'por_pagar') { const fp = fin.querySelector('[data-fecha-pago]'); if (fp && fp.value) { b.fecha = fp.value; b.hora = null; } }
        else { b.hora = null; b.repeticion = null; b.fecha_limite = null; }
      }
      if (fin && b.tipo === 'pago') { b.concepto = fin.querySelector('[data-concepto]').value; const bo = fin.querySelector('[data-bolsillo]'); b.bolsillo = bo && bo.value ? +bo.value : null; }
      const regalo = resultado.querySelector(`[data-regalo="${i}"]`);
      b.regalo = !!(regalo && regalo.checked && b.tipo === 'cumpleanos');
      return b;
    });
  }

  async function guardar() {
    const boton = $('guardarBorrador');
    boton.disabled = true; boton.textContent = 'Guardando…';
    const todos = leerBorradores();
    const quedan = propuestos.map((p) => !p.descartado);
    const borradores = todos.filter((_, i) => quedan[i]);
    const propuestosGuardar = propuestos.filter((_, i) => quedan[i]);
    if (propuestos.some((p) => p.duplicado && !p.descartado && !p.es_otro_gasto)) {
      alerta('Ese pago parece repetido: dime si ya estaba guardado o si es otro gasto.'); boton.disabled = false; boton.textContent = 'Sí, hazlo';
      const d = resultado.querySelector('[data-duplicado]'); if (d) d.scrollIntoView({ block: 'center', behavior: 'smooth' }); return;
    }
    if (!borradores.length) { location.reload(); return; }
    const sinHora = borradores.findIndex((b, i) => propuestosGuardar[i].hora_obligatoria && !b.hora);
    if (sinHora >= 0) {
      alerta('Elige a qué hora te recuerdo: así sé cuándo avisarte.'); boton.disabled = false; boton.textContent = 'Sí, hazlo';
      const bl = resultado.querySelector(`[data-hora-bloque="${sinHora}"]`); if (bl) bl.scrollIntoView({ block: 'center', behavior: 'smooth' }); return;
    }
    const sinDiaPago = borradores.find((b) => b.tipo === 'pago' && b.estado === 'por_pagar' && !b.fecha && !b.fecha_limite);
    if (sinDiaPago) { alerta('¿Para qué día es el pago? Elige la fecha para recordártelo.'); boton.disabled = false; boton.textContent = 'Sí, hazlo'; return; }
    const sinFecha = borradores.find((b) => b.repeticion && !b.fecha);
    if (sinFecha) { alerta('Para repetir hace falta la primera fecha.'); boton.disabled = false; boton.textContent = 'Sí, hazlo'; return; }
    try {
      await post('/api/guardar', { borradores, propuestos: propuestosGuardar, autorizo_salud: !!($('autorizoSalud') && $('autorizoSalud').checked) });
      mostrar(`<div class="p-5 flex items-center gap-3"><span class="flex items-center justify-center w-8 h-8 rounded-full bg-primary-600 text-white"><svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="3"><path d="M5 13l4 4L19 7"/></svg></span><p class="font-medium">Listo, quedó guardado. Yo te aviso.</p></div>`);
      campo.value = '';
      // Recargar solo cuando termine de hablar, para no cortar la frase ni mover la pantalla a mitad.
      await Promise.all([decir('Listo. Yo te aviso.'), new Promise((r) => setTimeout(r, 1500))]);
      location.reload();
    } catch (err) {
      boton.disabled = false; boton.textContent = 'Sí, hazlo';
      if (err.datos && err.datos.pide_salud && !$('autorizoSalud')) {
        boton.insertAdjacentHTML('beforebegin', '<label class="flex items-start w-full gap-3 mb-2 text-sm cursor-pointer"><input type="checkbox" id="autorizoSalud" class="casilla"> <span>Autorizo guardar este dato de salud (Ley 1581).</span></label>');
      }
      alerta(err.message);
    }
  }

  // ---------- Voz: reconocimiento del navegador; si no hay, se graba y se entiende por internet (Whisper) ----------
  const Reconocedor = window.SpeechRecognition || window.webkitSpeechRecognition;
  const mic = $('microfono'), capa = $('escuchando'), capaTexto = $('escuchandoTexto');
  let reco = null, grab = null, auto = false;
  // Si el navegador no deja abrir el micrófono sin un toque, en vez de un error se deja listo para escribir.
  const sinPermiso = () => { if (auto) { auto = false; campo.focus(); return; } alerta('Permite el micrófono para hablarme. También puedes escribir.'); };
  const cerrarCapa = () => { capa.classList.add('hidden'); mic.classList.remove('animate-pulse'); };
  const abrirCapa = (texto) => { capa.classList.remove('hidden'); capaTexto.textContent = texto; mic.classList.add('animate-pulse'); try { navigator.vibrate && navigator.vibrate(40); } catch (_) {} };
  $('listo').addEventListener('click', () => {
    if (grab) { grab.terminar(); return; }
    const v = sesionVoz; if (v) { v.dicho = (v.dicho + ' ' + (v.tramo || '')).trim(); v.tramo = ''; terminarVoz(true); }
  });
  $('cancelarVoz').addEventListener('click', () => { if (grab) grab.terminar(true); else terminarVoz(false); });
  // iPhone corta el reconocimiento en la primera pausa ("me puedes ayudar…" y se acaba). Por eso, si se corta, se vuelve a
  // escuchar y se suma lo dicho; solo termina con 4 segundos de silencio, con "Listo" o a los 60 segundos.
  const SILENCIO = 4000, MAXIMO = 60000, SIN_HABLAR = 9000;
  let sesionVoz = null;
  const terminarVoz = (enviarlo) => {
    const v = sesionVoz; if (!v) return;
    sesionVoz = null; reco = null; clearTimeout(v.silencio); clearTimeout(v.tope); cerrarCapa();
    try { v.r && v.r.abort(); } catch (_) {}
    const texto = (v.dicho + ' ' + v.parcial).trim();
    if (enviarlo && texto) { confirmarDictado(texto); }
    else if (enviarlo) alerta('No te escuché. Toca el micrófono e intenta otra vez.');
  };
  function escucharTramo(v) {
    const r = new Reconocedor(); v.r = r; reco = r;
    r.lang = 'es-CO'; r.interimResults = true; r.continuous = true; r.maxAlternatives = 1;
    r.onaudiostart = () => { v.arranco = true; };
    r.onresult = (e) => {
      let fin = '', parcial = '';
      for (let i = e.resultIndex; i < e.results.length; i++) { if (e.results[i].isFinal) fin += e.results[i][0].transcript + ' '; else parcial += e.results[i][0].transcript; }
      // Safari a veces repite todo en cada resultado: se toma la lista completa de este tramo
      const todo = Array.from(e.results).map((x) => x[0].transcript).join(' ').trim();
      v.tramo = todo; v.parcial = ''; v.ultima = Date.now();
      const visible = (v.dicho + ' ' + todo).trim();
      capaTexto.textContent = '“' + visible + '”'; campo.value = visible;
      clearTimeout(v.silencio); v.silencio = setTimeout(() => { v.dicho = (v.dicho + ' ' + (v.tramo || '')).trim(); v.tramo = ''; terminarVoz(true); }, SILENCIO);
    };
    r.onerror = (e) => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') { sesionVoz = null; reco = null; cerrarCapa(); sinPermiso(); return; }
      if (!v.arranco && ['network', 'language-not-supported'].includes(e.error)) { sesionVoz = null; reco = null; cerrarCapa(); try { localStorage.setItem('vozPorInternet', '1'); } catch (_) {} grabar(); }
    };
    r.onend = () => {
      if (sesionVoz !== v) return;
      v.dicho = (v.dicho + ' ' + (v.tramo || '')).trim(); v.tramo = '';
      const t = Date.now();
      const callado = v.dicho ? t - v.ultima >= SILENCIO : t - v.inicio >= SIN_HABLAR;
      if (callado || t - v.inicio >= MAXIMO) { terminarVoz(true); return; }
      try { escucharTramo(v); } catch (_) { terminarVoz(true); }  // se cortó en una pausa: sigue escuchando
    };
    r.start();
  }
  mic.addEventListener('click', () => {
    if (reco || grab || sesionVoz) { if (grab) grab.terminar(true); else terminarVoz(false); return; }
    try { speechSynthesis.cancel(); } catch (_) {}
    let porInternet = false; try { porInternet = !!localStorage.getItem('vozPorInternet'); } catch (_) {}
    // En iPhone/iPad el reconocimiento de Safari se corta en las pausas y deja de responder tras unas preguntas
    // (sobre todo después de leer la respuesta en voz alta). Ahí se graba el audio y lo entiende Whisper.
    const esIOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    if (!Reconocedor || porInternet || esIOS) { grabar(); return; }
    abrirCapa('Te escucho…');
    const v = { dicho: '', tramo: '', parcial: '', inicio: Date.now(), ultima: Date.now(), arranco: false, silencio: null, r: null };
    sesionVoz = v;
    v.tope = setTimeout(() => terminarVoz(true), MAXIMO);
    try { escucharTramo(v); } catch (_) { sesionVoz = null; reco = null; cerrarCapa(); grabar(); }
  });

  // ---------- Léeme esto (copiado de AcompañApp): una foto de la etiqueta, la factura o la carta, y te la leo en voz alta ----------
  const camLeer = $('camLeer');
  function abrirCamara() { try { speechSynthesis.cancel(); } catch (_) {} camLeer.value = ''; camLeer.click(); }
  function pintarLectura(titulo, texto, lista, gasto) {
    mostrar(`<div class="relative p-5"><button type="button" class="absolute flex items-center justify-center w-9 h-9 text-xl text-gray-500 rounded-full top-2 right-2 hover:bg-plata-100 dark:hover:bg-gray-700" data-cerrar-lectura aria-label="Cerrar">×</button>
      <p class="mb-2 pr-10 text-xs font-semibold tracking-wide uppercase text-plata-600">${esc(titulo)}</p>
      <p class="text-lg leading-relaxed whitespace-pre-line">${esc(texto)}</p>
      ${gasto ? '<div class="p-4 mt-4 text-lg border rounded-2xl border-primary-700 bg-primary-50 dark:bg-gray-700" data-gasto-aviso></div>' : ''}
      <div class="flex flex-wrap gap-2 mt-4"><button type="button" class="boton" data-releer>Escuchar otra vez</button>
      ${lista ? `<button type="button" class="boton" data-guardar-lista>Agregar a mi lista de ${esc(lista.lista.nombre)}</button>` : ''}
      ${fotoActual ? '<button type="button" class="boton-claro" data-a-archivo>Guardar la foto en Mi archivo</button>' : ''}
      <button type="button" class="boton-claro" data-callar>Detener</button><button type="button" class="boton-claro" data-otra-foto>Otra foto</button>
      <button type="button" class="boton-claro" data-cerrar-lectura>Cerrar</button></div></div>`);
    resultado.querySelectorAll('[data-cerrar-lectura]').forEach((b) => { b.onclick = () => { try { speechSynthesis.cancel(); } catch (_) {} resultado.classList.add('hidden'); resultado.innerHTML = ''; }; });
    resultado.querySelector('[data-releer]').onclick = () => { porVoz = true; decir(texto); };
    resultado.querySelector('[data-callar]').onclick = () => { try { speechSynthesis.cancel(); } catch (_) {} };
    resultado.querySelector('[data-otra-foto]').onclick = abrirCamara;
    const gl = resultado.querySelector('[data-guardar-lista]');
    if (gl) gl.onclick = () => { try { speechSynthesis.cancel(); } catch (_) {} const nombre = lista.lista.nombre; pintarLista({ ...lista, respuesta: lista.lista.id ? `Agrego esto a la lista ${nombre}.` : `Creo la lista ${nombre} y agrego esto.`, volver: () => pintarLectura(titulo, texto, lista, gasto) }, true); };
    if (gasto) ({ cobro: preguntarCobro, duda: preguntarDuda }[gasto.tipo] || guardarFactura)(gasto, resultado.querySelector('[data-gasto-aviso]'));
    porVoz = true; decir(texto);
    resultado.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  // Una factura o tirilla de algo ya pagado se guarda sola como gasto pagado (sin preguntar). El aviso deja «Deshacer» y «Cambiar concepto».
  // Si hace un momento ya había un gasto por el mismo monto (PR de duplicados), pregunta antes de repetirlo.
  async function guardarFactura(g, caja, otro) {
    if (!caja) return;
    caja.innerHTML = '<p class="text-base text-gray-600 dark:text-gray-300">Guardando el gasto…</p>';
    const b = { tipo: 'pago', titulo: g.titulo, monto: g.monto, fecha: g.fecha || null, estado: 'pagado', concepto: g.concepto, origen: 'ia', frase: 'Foto de factura', es_otro_gasto: !!otro };
    try {
      const r = await post('/api/guardar', { borradores: [b], propuestos: [{ ...b }] });
      const id = r.guardados && r.guardados[0] && r.guardados[0].id;
      if (!id) {
        caja.innerHTML = `<p class="text-base">Ya tenías un gasto por <b>${esc(g.monto_texto)}</b> guardado hace poco, así que no lo repetí. ¿Es otro gasto?</p>
          <div class="flex flex-wrap gap-2 mt-3"><button type="button" class="boton" data-otro>Sí, es otro gasto</button><button type="button" class="boton-claro" data-mismo>No, ya estaba</button></div>`;
        caja.querySelector('[data-otro]').onclick = () => guardarFactura(g, caja, true);
        caja.querySelector('[data-mismo]').onclick = () => { caja.remove(); };
        return;
      }
      avisoGasto(g, id, caja, r.avisos);
    } catch (err) {
      caja.innerHTML = `<p class="text-base">No pude guardarlo como gasto. ${esc(err.message)}</p><div class="flex gap-2 mt-3"><button type="button" class="boton-claro" data-reintentar>Intentar otra vez</button></div>`;
      caja.querySelector('[data-reintentar]').onclick = () => guardarFactura(g, caja, otro);
    }
  }
  function avisoGasto(g, id, caja, avisos) {
    const nombre = (g.conceptos.find(([k]) => k === g.concepto) || [0, g.concepto_nombre])[1];
    caja.innerHTML = `<p class="font-semibold">Guardé ${esc(g.monto_texto)} en ${esc(nombre)}.</p>
      ${(avisos || []).map((a) => `<p class="mt-1 text-sm text-amber-800">${esc(a)}</p>`).join('')}
      <div class="flex flex-wrap items-center gap-2 mt-3"><button type="button" class="boton-claro" data-deshacer>Deshacer</button>
      <label class="text-sm font-medium">Cambiar concepto <select class="p-2 text-base border border-plata-200 rounded-xl dark:bg-gray-800 dark:border-gray-700" data-cambiar>${g.conceptos.map(([k, n]) => `<option value="${esc(k)}"${k === g.concepto ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select></label></div>`;
    caja.querySelector('[data-deshacer]').onclick = async () => {
      try { await post('/api/gasto/deshacer', { id }); caja.innerHTML = `<p class="text-base">Listo, borré ese gasto.</p><div class="mt-3"><button type="button" class="boton-claro" data-volver-guardar>Guardarlo otra vez</button></div>`; caja.querySelector('[data-volver-guardar]').onclick = () => guardarFactura(g, caja, true); }
      catch (err) { alerta(err.message); }
    };
    caja.querySelector('[data-cambiar]').onchange = async (e) => {
      try { const j = await post('/api/gasto/concepto', { id, concepto: e.target.value }); g.concepto = e.target.value; avisoGasto(g, id, caja, []); caja.querySelector('p').textContent = `Listo: quedó en ${j.nombre}.`; }
      catch (err) { alerta(err.message); }
    };
  }
  // Factura por pagar (luz, agua, gas, internet): no se guarda sola. Dos botones: «Recuérdame pagarla» o «Ya la pagué».
  function preguntarCobro(g, caja) {
    if (!caja) return;
    const datos = [g.monto_texto, g.limite_texto ? 'vence el ' + g.limite_texto : ''].filter(Boolean).join(', ');
    caja.innerHTML = `<p class="font-semibold">Esta factura todavía hay que pagarla${datos ? ' (' + esc(datos) + ')' : ''}.</p>
      <div class="flex flex-wrap gap-2 mt-3"><button type="button" class="boton" data-recordar>Recuérdame pagarla</button><button type="button" class="boton-claro" data-pagada>Ya la pagué</button></div>`;
    caja.querySelector('[data-pagada]').onclick = () => guardarFactura(g, caja);
    caja.querySelector('[data-recordar]').onclick = () => programarCobro(g, caja, () => preguntarCobro(g, caja));
  }
  // Guarda el cobro como pago por pagar con recordatorio; «volver» repinta la pregunta de la que vino.
  async function programarCobro(g, caja, volver) {
    const b = { tipo: 'pago', titulo: g.titulo, monto: g.monto, fecha: g.fecha_limite || null, fecha_limite: g.fecha_limite || null, aviso_antes: 1440, concepto: g.concepto, origen: 'ia', frase: 'Foto de factura por pagar', es_otro_gasto: true };
    try {
      const r = await post('/api/guardar', { borradores: [b], propuestos: [{ ...b }] });
      const id = r.guardados && r.guardados[0] && r.guardados[0].id;
      caja.innerHTML = `<p class="font-semibold">Listo. Te lo recuerdo${g.limite_texto ? ' antes del ' + esc(g.limite_texto) : ' en Pagos (sin fecha límite, ponla allí)'}.</p>
        <div class="flex flex-wrap gap-2 mt-3"><button type="button" class="boton-claro" data-deshacer>Deshacer</button></div>`;
      caja.querySelector('[data-deshacer]').onclick = async () => { try { if (id) await post('/api/gasto/deshacer', { id }); volver(); } catch (err) { alerta(err.message); } };
    } catch (err) { alerta(err.message); }
  }
  // No se sabe si la factura ya está pagada (o no se leyó el total): siempre se ofrecen las dos opciones.
  function preguntarDuda(g, caja) {
    if (!caja) return;
    const nombre = (g.conceptos.find(([k]) => k === g.concepto) || [0, g.concepto_nombre])[1];
    caja.innerHTML = `<p class="font-semibold">${g.monto ? 'Total ' + esc(g.monto_texto) + ' · ' + esc(g.titulo) + ' (' + esc(nombre) + ').' : 'No alcancé a leer el total.'} ¿Qué hago con esta factura?</p>
      ${g.monto ? '' : '<label class="block mt-2 text-sm font-medium">Escribe el total<input class="w-full p-2 mt-1 text-base border border-plata-200 rounded-xl dark:bg-gray-800 dark:border-gray-700" inputmode="numeric" data-total placeholder="Ej: 131900"></label>'}
      <div class="flex flex-wrap gap-2 mt-3"><button type="button" class="boton" data-ya>Ya la pagué: guardar como gasto</button><button type="button" class="boton-claro" data-programar>Programar para pagarla</button></div>`;
    const total = () => {
      if (g.monto) return true;
      const n = parseInt(((caja.querySelector('[data-total]') || {}).value || '').replace(/\D/g, ''), 10);
      if (!n) { alerta('Escribe el total de la factura.'); return false; }
      g.monto = n; g.monto_texto = '$' + n.toLocaleString('es-CO'); return true;
    };
    caja.querySelector('[data-ya]').onclick = () => { if (total()) guardarFactura(g, caja); };
    caja.querySelector('[data-programar]').onclick = () => { if (total()) programarCobro(g, caja, () => preguntarDuda(g, caja)); };
  }
  // ---------- Mi archivo: guardar la foto (achicada) con título y categoría que la persona confirma ----------
  const CATS_ARCHIVO = [['documentos', 'Documentos'], ['recibos', 'Recibos y garantías'], ['recetas', 'Recetas médicas'], ['otros', 'Otros']];
  let fotoActual = null;
  async function guardarArchivo(foto, titulo, categoria, caja) {
    caja.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    let j = {}, ok = false;
    try {
      const r = await fetch(P + '/api/archivo/guardar?titulo=' + encodeURIComponent(titulo) + '&categoria=' + encodeURIComponent(categoria), { method: 'POST', body: foto, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf(), 'Content-Type': foto.type || 'image/jpeg' } });
      j = await r.json().catch(() => ({})); ok = r.ok;
    } catch (_) { j = { error: 'Se cortó la conexión. Intenta otra vez.' }; }
    if (!ok) { caja.querySelectorAll('button').forEach((b) => { b.disabled = false; }); alerta(j.error || 'No pude guardar la foto.'); return; }
    mostrar(`<div class="p-5"><p class="text-xl font-extrabold">Listo, guardé «${esc(j.titulo)}» en Mi archivo.</p><p class="mt-1 text-lg text-plata-600">${esc(j.categoria)}</p>
      <div class="flex flex-col gap-3 mt-5"><a class="boton" style="min-height:3.75rem;font-size:1.15rem" href="${P}/archivo/">Ver Mi archivo</a><button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-cerrar>Cerrar</button></div></div>`);
    resultado.querySelector('[data-cerrar]').onclick = () => { resultado.classList.add('hidden'); resultado.innerHTML = ''; };
  }
  // Tarjeta con título editable y categoría. «extra» agrega botones debajo (Es otra cosa, Solo léemela, Volver).
  function tarjetaArchivo(foto, { encabezado, titulo, categoria, extra }) {
    mostrar(`<div class="p-5">${encabezado}
      <label class="block mt-4 mb-1 text-sm font-semibold">Título</label><input data-titulo maxlength="120" value="${esc(titulo)}" class="w-full p-3 text-lg border border-plata-300 rounded-xl dark:bg-gray-800">
      <label class="block mt-3 mb-1 text-sm font-semibold">Dónde lo guardo</label><select data-cat class="w-full p-3 text-lg border border-plata-300 rounded-xl dark:bg-gray-800">${CATS_ARCHIVO.map(([v, t]) => `<option value="${v}"${v === categoria ? ' selected' : ''}>${t}</option>`).join('')}</select>
      <div class="flex flex-col gap-3 mt-5"><button type="button" class="boton" style="min-height:3.75rem;font-size:1.15rem" data-guardar-arch>Sí, guardar en Mi archivo</button>${extra || ''}</div></div>`);
    const caja = resultado;
    caja.querySelector('[data-guardar-arch]').onclick = () => guardarArchivo(foto, caja.querySelector('[data-titulo]').value.trim() || 'Documento', caja.querySelector('[data-cat]').value, caja);
    return caja;
  }
  // ---------- Cierre de la compra: la factura contra la lista de mercado abierta ----------
  // Tres bloques (Se compró / No se compró / Se compró de más). La persona corrige tocando las casillas y confirma; nada se guarda antes.
  function pintarCierre(j, foto) {
    const c = j.cierre, g = j.gasto;
    const e = { compro: c.compro.map((x) => ({ ...x })), no: c.no_compro.map((x) => ({ ...x })), mas: c.de_mas.map((n) => n) };
    let conGasto = !!(g && g.tipo === 'compra' && g.monto);
    const fila = (txt, marcada, attr, etiqueta) => `<button type="button" ${attr} class="flex items-start w-full gap-3 py-2 text-left" style="min-height:3.25rem">
      <span style="width:1.75rem;height:1.75rem;min-width:1.75rem;margin-top:.1rem;align-self:flex-start" class="inline-flex items-center justify-center flex-none border-2 rounded-lg border-primary-700 ${marcada ? 'bg-primary-700 text-white' : ''}" aria-hidden="true">${marcada ? '✓' : ''}</span>
      <span class="flex-1 text-lg">${esc(txt)}</span>${etiqueta ? '<span class="px-2 py-1 text-sm font-bold rounded-full bg-amber-200 text-amber-900">no estaba</span>' : ''}</button>`;
    const bloque = (titulo, n, filas, nota) => `<div class="p-4 mt-3 border rounded-2xl border-plata-200 bg-white dark:bg-gray-800"><div class="flex items-center justify-between"><p class="text-lg font-extrabold">${titulo}</p><p class="text-lg font-bold">${n}</p></div>${filas || '<p class="py-2 text-base text-plata-600">Ninguno</p>'}${nota && n ? `<p class="mt-1 text-sm text-plata-600">${nota}</p>` : ''}</div>`;
    const pintar = () => {
      mostrar(`<div class="p-5"><p class="text-2xl font-extrabold leading-tight">Así quedó tu compra</p>
        <p class="mt-1 text-base text-plata-600">${esc(g && g.titulo ? 'Factura de ' + g.titulo : 'Tu factura')} · lista ${esc(c.lista)}. Toca una casilla si algo está mal.</p>
        ${j.parcial ? `<p class="p-3 mt-3 text-base font-semibold rounded-2xl bg-amber-100 text-amber-900">Leí ${j.parcial.leidos} de ${j.parcial.esperados} ítems de la tirilla. Falta parte: toca «Mi tirilla tiene otra foto» y toma lo que falta.</p>` : ''}
        ${bloque('Se compró', e.compro.length, e.compro.map((x, i) => fila(x.nombre, true, `data-a-no="${i}"`)).join(''), '')}
        ${bloque('No se compró', e.no.length, e.no.map((x, i) => fila(x.nombre, false, `data-a-si="${i}"`)).join(''), 'Pasan a la próxima semana')}
        ${bloque('Se compró de más', e.mas.length, e.mas.map((n, i) => fila(n, true, `data-quitar="${i}"`, true)).join(''), 'Toca para quitarlo de aquí')}
        ${g && g.monto ? `<button type="button" data-gasto class="flex items-start w-full gap-3 p-3 mt-3 text-left border rounded-2xl border-plata-200" style="min-height:3.5rem"><span style="width:1.75rem;height:1.75rem;min-width:1.75rem;margin-top:.1rem;align-self:flex-start" class="inline-flex items-center justify-center flex-none border-2 rounded-lg border-primary-700 ${conGasto ? 'bg-primary-700 text-white' : ''}" aria-hidden="true">${conGasto ? '✓' : ''}</span><span class="text-lg">Guardar la factura como gasto pagado (${esc(g.monto_texto)})</span></button>` : ''}
        <div class="flex flex-col gap-3 mt-5"><button type="button" class="boton" style="min-height:3.75rem;font-size:1.15rem" data-confirmar>Confirmar</button>
        <button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-proxima>Guardar para la próxima semana</button>
        <button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-otra-parte>Mi tirilla tiene otra foto</button>
        <button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-descartar>Descartar</button></div></div>`);
      const q = (x) => resultado.querySelectorAll(x);
      q('[data-a-no]').forEach((b) => { b.onclick = () => { e.no.push(e.compro.splice(+b.dataset.aNo, 1)[0]); pintar(); }; });
      q('[data-a-si]').forEach((b) => { b.onclick = () => { e.compro.push(e.no.splice(+b.dataset.aSi, 1)[0]); pintar(); }; });
      q('[data-quitar]').forEach((b) => { b.onclick = () => { e.mas.splice(+b.dataset.quitar, 1); pintar(); }; });
      const gb = resultado.querySelector('[data-gasto]'); if (gb) gb.onclick = () => { conGasto = !conGasto; pintar(); };
      resultado.querySelector('[data-descartar]').onclick = () => { resultado.classList.add('hidden'); resultado.innerHTML = ''; };  // descarta la lectura: no se guarda nada
      resultado.querySelector('[data-otra-parte]').onclick = () => { parteDe = { j, foto }; abrirCamara(); };
      resultado.querySelector('[data-confirmar]').onclick = () => cerrar(false);
      resultado.querySelector('[data-proxima]').onclick = () => cerrar(true);
    };
    async function cerrar(proxima) {
      try {
        const r = await post('/api/mercado/cerrar', { lista_id: c.lista_id, comprados: e.compro.map((x) => x.id), no_comprados: e.no.map((x) => x.id), de_mas: e.mas, proxima });
        mostrar(`<div class="p-5"><p class="text-xl font-extrabold">Listo, cerré tu compra.</p>
          <p class="mt-1 text-lg text-plata-600">${e.compro.length} marcado${e.compro.length === 1 ? '' : 's'}${r.quedan ? (proxima ? ` · ${r.quedan} pasa${r.quedan === 1 ? '' : 'n'} a la próxima semana` : ` · ${r.quedan} sigue${r.quedan === 1 ? '' : 'n'} pendiente${r.quedan === 1 ? '' : 's'}`) : ' · no faltó nada'}.</p>
          ${conGasto ? '<div class="p-4 mt-4 text-lg border rounded-2xl border-primary-700 bg-primary-50 dark:bg-gray-700" data-gasto-aviso></div>' : ''}
          <div class="flex flex-col gap-3 mt-5"><button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-cerrar>Cerrar</button></div></div>`);
        resultado.querySelector('[data-cerrar]').onclick = () => { resultado.classList.add('hidden'); resultado.innerHTML = ''; };
        if (conGasto) guardarFactura(g, resultado.querySelector('[data-gasto-aviso]'));
      } catch (err) { alerta(err.message); }
    }
    pintar();
  }
  // Tirilla larga en dos fotos: se lee la otra parte, se juntan los productos (sin repetir) y se compra UNA sola vez, con un solo gasto.
  let parteDe = null;
  async function leerParte(archivo, previo) {
    mostrar(`<div class="p-5 flex items-center gap-3 text-sm text-gray-500"><span class="onda text-primary-700"><span></span><span></span><span></span></span> Un momento, estoy leyendo la otra parte…</div>`);
    try {
      let foto2 = archivo; try { foto2 = await achicarFoto(archivo); } catch (_) {}
      const r = await fetch(P + '/api/leer?parte=1', { method: 'POST', body: foto2, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf(), 'Content-Type': foto2.type || 'image/jpeg' } });
      const k = await r.json().catch(() => ({}));
      if (!r.ok) { alerta(k.error || 'No pude leer esa foto.'); pintarCierre(previo.j, previo.foto); return; }
      const vistos = new Set(), prods = [];
      [...(previo.j.productos || []), ...(k.productos || [])].forEach((n) => { const c = String(n).toLowerCase().trim(); if (c && !vistos.has(c)) { vistos.add(c); prods.push(n); } });
      const cmp = await post('/api/mercado/comparar', { productos: prods });
      const g = previo.j.gasto ? { ...previo.j.gasto } : null;
      if (g && k.total) { g.monto = k.total; g.monto_texto = k.total_texto; g.tipo = 'compra'; }
      const esp = previo.j.parcial ? previo.j.parcial.esperados : 0;
      pintarCierre({ ...previo.j, cierre: cmp.cierre, gasto: g, productos: prods, parcial: esp && prods.length < esp * 0.9 ? { leidos: prods.length, esperados: esp } : null, texto: (previo.j.texto || '') + '\n' + (k.texto || '') }, previo.foto);
    } catch (err) { alerta(err.message || 'No pude leer esa foto.'); pintarCierre(previo.j, previo.foto); }
  }
  // Tirilla angosta y larga: a 1600 px la letra queda ilegible. Se corta la foto ORIGINAL en franjas con traslape, se lee cada una y se juntan.
  function cargarImagen(archivo) {
    return new Promise((ok, no) => { const img = new Image(), url = URL.createObjectURL(archivo); img.onload = () => { URL.revokeObjectURL(url); ok(img); }; img.onerror = () => { URL.revokeObjectURL(url); no(new Error('foto')); }; img.src = url; });
  }
  async function leerEnFranjas(archivo, foto) {
    const aviso = (t) => mostrar(`<div class="p-5 flex items-center gap-3 text-sm text-gray-500"><span class="onda text-primary-700"><span></span><span></span><span></span></span> ${t}</div>`);
    aviso('Es una tirilla larga: la leo por partes para que no se me pase nada…');
    try {
      const img = await cargarImagen(archivo);
      let w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
      const kMax = Math.min(1, Math.sqrt(16e6 / (w * h)));  // iPhone no dibuja canvas de más de ~16 millones de píxeles
      const n = h / w > 2.6 ? 4 : 3, alto = h / n, solape = alto * 0.12;
      const productos = [], control = { COMERCIO: '', CATEGORIA: '', FECHA: '', ITEMS: '', TOTAL: '' };
      let leidas = 0;
      for (let i = 0; i < n; i++) {
        aviso(`Leyendo la parte ${i + 1} de ${n}…`);
        const y0 = Math.max(0, i * alto - solape), y1 = Math.min(h, (i + 1) * alto + solape), hh = y1 - y0;
        const k = Math.min(kMax, 2400 / Math.max(w, hh));
        const c = document.createElement('canvas'); c.width = Math.round(w * k); c.height = Math.round(hh * k);
        c.getContext('2d').drawImage(img, 0, y0, w, hh, 0, 0, c.width, c.height);
        const blob = await new Promise((ok) => c.toBlob(ok, 'image/jpeg', 0.85));
        let k2 = null;
        for (let intento = 0; intento < 4; intento++) {  // la IA a veces responde de menos o pide esperar: se reintenta la franja (hasta 4 veces)
          try {
            const r = await fetch(P + '/api/leer?franja=1', { method: 'POST', body: blob, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf(), 'Content-Type': 'image/jpeg' } });
            const d = await r.json().catch(() => ({}));
            if (r.ok) { if (!k2 || (d.productos || []).length > (k2.productos || []).length) k2 = d; if ((k2.productos || []).length >= 6) break; }
            else if (r.status === 429) { await new Promise((ok) => setTimeout(ok, 8000)); } else if (r.status !== 422) break;
          } catch (_) { await new Promise((ok) => setTimeout(ok, 1500)); }
          if (k2 && intento >= 1) break;
        }
        if (!k2) continue;
        leidas++;
        productos.push(...(k2.productos || []));
        const ct = k2.control || {};
        ['COMERCIO', 'CATEGORIA', 'FECHA'].forEach((f) => { if (!control[f] && ct[f]) control[f] = ct[f]; });
        if (ct.ITEMS && +ct.ITEMS > +(control.ITEMS || 0)) control.ITEMS = ct.ITEMS;
        if (ct.TOTAL) control.TOTAL = ct.TOTAL;  // el total está al final de la tirilla: gana la última franja que lo vio
        if (i < n - 1) await new Promise((ok) => setTimeout(ok, 1500));  // Groq limita los tokens por minuto
      }
      if (!leidas) { pintarLectura('No pude leerla', 'No pude leer la tirilla. Estírala sobre una mesa, acércate para que ocupe todo el ancho de la foto y con buena luz. Si es muy larga, tómala en dos fotos: arriba y abajo.'); return; }
      const r = await fetch(P + '/api/tirilla/juntar', { method: 'POST', body: JSON.stringify({ control, productos }), credentials: 'same-origin', headers: { 'X-CSRFToken': csrf(), 'Content-Type': 'application/json' } });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) { pintarLectura('No pude leerla', j.error || 'No pude leer la tirilla.'); return; }
      confirmarFoto(j, foto);
    } catch (_) { pintarLectura('No pude leerla', 'No pude leer la tirilla. Intenta otra vez, con la tirilla estirada y la foto de cerca.'); }
  }
  // Después de la foto: «Esto parece…» con tres botones grandes. Nada se guarda hasta que la persona toca el primero.
  function confirmarFoto(j, foto) {
    const texto = j.texto || 'No alcancé a ver texto en la foto.', g = j.gasto, clase = j.clase || 'otro';
    const leer = () => pintarLectura('Esto dice', texto, j.lista, null);
    // «Solo léemela» en un documento: ahí sí se manda a leer completo (antes solo se identificó, sin copiar sus datos).
    const leerCompleto = async () => {
      mostrar('<div class="p-5 flex items-center gap-3 text-sm text-gray-500"><span class="onda text-primary-700"><span></span><span></span><span></span></span> Un momento, lo estoy leyendo…</div>');
      try {
        const r = await fetch(P + '/api/leer?leer=1', { method: 'POST', body: foto, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf(), 'Content-Type': foto.type || 'image/jpeg' } });
        const k = await r.json().catch(() => ({}));
        pintarLectura(r.ok ? 'Esto dice' : 'No pude leerla', r.ok ? (k.texto || 'No alcancé a ver texto en la foto.') : (k.error || 'No pude leer la foto.'), r.ok ? k.lista : null, null);
      } catch (_) { pintarLectura('No pude leerla', 'Se cortó la conexión. Intenta otra vez.'); }
    };
    if (clase === 'documento') {
      const ar = j.archivo || { titulo: 'Documento', categoria: 'documentos' };
      const c = tarjetaArchivo(foto, { encabezado: '<p class="text-xs font-semibold tracking-wide uppercase text-plata-600">Esto parece</p><p class="mt-1 text-2xl font-extrabold leading-tight">Un documento</p>', titulo: ar.titulo, categoria: ar.categoria,
        extra: `<button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-otra>Es otra cosa ▾</button>
          <div class="hidden flex-col gap-2" data-opciones><button type="button" class="boton-claro" data-op-lugar>Es un lugar para guardar</button></div>
          <button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-solo>Solo léemela</button>` });
      c.querySelector('[data-solo]').onclick = leerCompleto;
      c.querySelector('[data-otra]').onclick = () => { const o = c.querySelector('[data-opciones]'); o.classList.toggle('hidden'); o.classList.toggle('flex'); };
      c.querySelector('[data-op-lugar]').onclick = () => lugarDesdeFoto(foto);
      return;
    }
    const dinero = g && g.monto_texto ? ' de ' + g.monto_texto : '';
    const parcialTxt = j.parcial ? `Leí ${j.parcial.leidos} de ${j.parcial.esperados} ítems de la tirilla.` : '';
    const casos = {
      cierre: ['la compra de tu lista de mercado', g && g.titulo, 'Sí, revisar mi compra', () => pintarCierre(j, foto)],
      compra: ['una factura o compra' + dinero, g && g.titulo, 'Sí, guardar el gasto', () => pintarLectura('Esto dice', texto, j.lista, g)],
      cobro: ['una factura por pagar' + dinero, g && g.titulo, 'Sí, ayúdame con esta factura', () => pintarLectura('Esto dice', texto, j.lista, g)],
      duda: ['una factura' + dinero, g && g.titulo, 'Sí, ayúdame con esta factura', () => pintarLectura('Esto dice', texto, j.lista, g)],
      lista: ['una lista', '', 'Sí, léemela', () => pintarLectura('Esto dice', texto, j.lista, null)],
      medicamento: ['un medicamento', '', 'Sí, léemelo', leer],
      lugar: ['un lugar para recordar', '', 'Sí, guardar el lugar', () => lugarDesdeFoto(foto)],
    };
    const caso = casos[clase];
    if (!caso) { leer(); return; }  // papel cualquiera: no hay nada que confirmar, se lee directo
    const [que, detalle, si, hacer] = caso;
    mostrar(`<div class="p-5"><p class="text-xs font-semibold tracking-wide uppercase text-plata-600">Esto parece</p>
      <p class="mt-1 text-2xl font-extrabold leading-tight">${esc(que.charAt(0).toUpperCase() + que.slice(1))}</p>
      ${detalle ? `<p class="mt-1 text-lg text-plata-600">${esc(detalle)}</p>` : ''}${parcialTxt ? `<p class="mt-2 text-base font-semibold text-amber-900">${esc(parcialTxt)} Mejor toma otra foto de lo que falta.</p>` : ''}
      <div class="flex flex-col gap-3 mt-5">
        <button type="button" class="boton" style="min-height:3.75rem;font-size:1.15rem" data-si>${esc(si)}</button>
        <button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-otra>Es otra cosa ▾</button>
        <div class="hidden flex-col gap-2" data-opciones>
          ${g && clase !== 'duda' ? '<button type="button" class="boton-claro" data-op-factura>Es una factura</button>' : ''}
          ${clase !== 'lugar' ? '<button type="button" class="boton-claro" data-op-lugar>Es un lugar para guardar</button>' : ''}
          <button type="button" class="boton-claro" data-op-doc>Es un documento para guardar</button>
        </div>
        <button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-solo>Solo léemela</button>
      </div></div>`);
    const q = (x) => resultado.querySelector(x);
    q('[data-si]').onclick = hacer;
    q('[data-solo]').onclick = leer;
    q('[data-otra]').onclick = () => { const o = q('[data-opciones]'); o.classList.toggle('hidden'); o.classList.toggle('flex'); };
    const f = q('[data-op-factura]'); if (f) f.onclick = () => pintarLectura('Esto dice', texto, j.lista, { ...g, tipo: 'duda' });
    const l = q('[data-op-lugar]'); if (l) l.onclick = () => lugarDesdeFoto(foto);
    q('[data-op-doc]').onclick = () => tarjetaArchivo(foto, { encabezado: '<p class="text-xl font-extrabold">Guardar en Mi archivo</p>', titulo: '', categoria: 'documentos', extra: '<button type="button" class="boton-claro" style="min-height:3.75rem;font-size:1.1rem" data-volver>Volver</button>' }).querySelector('[data-volver]').onclick = () => confirmarFoto(j, foto);
  }
  async function leerFoto(archivo) {
    mostrar(`<div class="p-5 flex items-center gap-3 text-sm text-gray-500"><span class="onda text-primary-700"><span></span><span></span><span></span></span> Un momento, estoy mirando la foto…</div>`);
    let foto = archivo;
    try { foto = await achicarFoto(archivo); } catch (_) {}
    fotoActual = foto;
    // Hasta 2 intentos: en iPhone a veces la conexión se corta justo al volver de la cámara ("Load failed")
    for (let intento = 1; intento <= 2; intento++) {
      const corte = new AbortController(), reloj = setTimeout(() => corte.abort(), 60000);
      try {
        const r = await fetch(P + '/api/leer', { method: 'POST', body: foto, signal: corte.signal, credentials: 'same-origin', headers: { 'X-CSRFToken': csrf(), 'Content-Type': foto.type || 'image/jpeg' } });
        clearTimeout(reloj);
        const j = await r.json().catch(() => ({}));
        if (!r.ok) { if (j.franjas) { leerEnFranjas(archivo, foto); return; } pintarLectura('No pude leerla', j.error || 'No pude leer la foto.'); return; }
        if (j.clase === 'duda' && j.gasto && !j.gasto.monto && !(j.productos || []).length) {  // una factura sin total ni productos en una foto alta y angosta: casi seguro letra diminuta
          const dim = await cargarImagen(archivo).catch(() => null);
          if (dim && (dim.naturalHeight || dim.height) / (dim.naturalWidth || dim.width) > 1.3) { leerEnFranjas(archivo, foto); return; }
        }
        confirmarFoto(j, foto);
        return;
      } catch (_) {
        clearTimeout(reloj);
        if (intento < 2) await new Promise((ok) => setTimeout(ok, 1500));
      }
    }
    pintarLectura('No pude leerla', 'Se cortó la conexión mientras leía la foto. Revisa el internet e intenta otra vez.');
  }
  // Un solo botón de foto: la app mira qué es y pide confirmación (Sí / Es otra cosa / Solo léemela).
  const botonFoto = $('leeme');
  if (botonFoto && camLeer) botonFoto.addEventListener('click', abrirCamara);
  if (camLeer) {
    camLeer.addEventListener('change', (e) => { const f = e.target.files && e.target.files[0]; if (f) { if (parteDe) { const p = parteDe; parteDe = null; decirUsuario('📷 Otra parte de la tirilla'); leerParte(f, p); return; } decirUsuario('📷 Foto'); leerFoto(f); } });
  }

  // El micrófono de la barra de abajo empieza a escuchar de una vez (sin pasar por el de arriba).
  document.querySelectorAll('[data-hablar]').forEach((a) => a.addEventListener('click', (e) => {
    e.preventDefault(); $('hablar').scrollIntoView({ behavior: 'smooth', block: 'start' }); mic.click();
  }));
  if (location.hash === '#hablar') {
    history.replaceState(null, '', location.pathname + location.search);
    setTimeout(() => { $('hablar').scrollIntoView({ block: 'start' }); auto = true; mic.click(); setTimeout(() => { auto = false; }, 4000); }, 250);
  }

  // Todo lo dictado se confirma en un aviso grande ANTES de interpretarlo: hasta el «Sí, es eso» no se manda nada al servidor
  // ni a ninguna IA para entenderlo. Las preguntas de solo lectura («¿cuánto gasté?») se contestan directo, sin aviso.
  const SOLO_LEER = /^\s*(¿|cu[aá]nt[oa]s?(?![a-zA-Záéíóúñ])|cu[aá]l(es)?(?![a-zA-Záéíóúñ])|qu[eé](?![a-zA-Záéíóúñ])|c[oó]mo(?![a-zA-Záéíóúñ])|cu[aá]ndo(?![a-zA-Záéíóúñ])|d[oó]nde(?![a-zA-Záéíóúñ])|qui[eé]n(es)?(?![a-zA-Záéíóúñ])|dime(?![a-zA-Záéíóúñ])|d[ií]game(?![a-zA-Záéíóúñ])|mu[eé]strame(?![a-zA-Záéíóúñ])|mu[eé]streme(?![a-zA-Záéíóúñ])|ens[eé]ñame(?![a-zA-Záéíóúñ])|l[eé]eme(?![a-zA-Záéíóúñ])|l[eé]e(me)?(?![a-zA-Záéíóúñ]))/i;
  const confirma = $('confirmaDictado');
  // Ruido (palabras repetidas, nombres sueltos, frases sin sentido): no se muestra "¿Dijiste esto?" ni se interpreta; se pide escribir
  function avisarRuido(mensaje) {
    cerrarCapa();
    mostrar(`<div class="p-5 border-l-4 border-amber-500"><div class="flex gap-3"><img src="${P}/static/marca/simbolo.png" class="w-8 h-8 rounded-lg shrink-0" alt=""><p class="text-base">${esc(mensaje)}</p></div></div>`);
    campo.value = ''; campo.focus();
  }
  async function confirmarDictado(texto, yaRevisado) {
    if (!yaRevisado && confirma && !SOLO_LEER.test(texto)) {
      try { const j = await post('/api/ruido', { texto }); if (j.ruido) { avisarRuido(j.mensaje); return; } } catch (_) {}
    }
    if (!confirma || SOLO_LEER.test(texto)) { campo.value = texto; porVoz = true; enviar(); return; }
    const t = $('confirmaTexto'), ed = $('confirmaEditar'), si = $('confirmaSi'), no = $('confirmaNo'), co = $('confirmaCorregir');
    let actual = texto, editando = false;
    const cerrar = () => { confirma.classList.add('hidden'); si.onclick = no.onclick = co.onclick = null; };
    const pintar = () => { t.textContent = '“' + actual + '”'; t.classList.toggle('hidden', editando); ed.classList.toggle('hidden', !editando); co.textContent = editando ? 'Volver' : 'Corregir'; si.textContent = editando ? 'Sí, así' : 'Sí, es eso'; };
    ed.value = actual; pintar(); confirma.classList.remove('hidden'); si.focus();
    try { navigator.vibrate && navigator.vibrate(40); } catch (_) {}
    si.onclick = () => { if (editando) actual = ed.value.trim() || actual; cerrar(); campo.value = actual; porVoz = true; enviar(); };
    no.onclick = () => { cerrar(); mic.click(); };
    co.onclick = () => { editando = !editando; if (editando) { ed.value = actual; pintar(); ed.focus(); } else { actual = ed.value.trim() || actual; pintar(); } };
  }

  async function grabar() {
    if (!navigator.mediaDevices || !window.MediaRecorder) { alerta('Este navegador no permite la voz. Escríbeme.'); return; }
    let flujo;
    try { flujo = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: true, autoGainControl: true } }); }
    catch (_) { sinPermiso(); return; }
    const tipo = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg'].find((t) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) || '';
    const rec = new MediaRecorder(flujo, tipo ? { mimeType: tipo } : {});
    const trozos = []; let cancelado = false, hablo = false, ultima = Date.now(), ctx, an, datos;
    const inicio = Date.now();
    abrirCapa('Te escucho…');
    try { ctx = new (window.AudioContext || window.webkitAudioContext)(); ctx.resume && ctx.resume(); an = ctx.createAnalyser(); an.fftSize = 1024; ctx.createMediaStreamSource(flujo).connect(an); datos = new Uint8Array(an.fftSize); } catch (_) { an = null; }
    // Si el iPhone no deja medir el volumen (contexto suspendido), no se corta solo: termina con "Listo" o a los 60 s.
    const midiendo = () => an && ctx && ctx.state === 'running';
    const nivel = () => { if (!midiendo()) return 0; an.getByteTimeDomainData(datos); let s = 0; for (const v of datos) { const x = (v - 128) / 128; s += x * x; } return Math.sqrt(s / datos.length); };
    const reloj = setInterval(() => {
      const t = Date.now(); if (nivel() > 0.03) { hablo = true; ultima = t; }
      const seg = Math.floor((t - inicio) / 1000);
      capaTexto.textContent = (hablo ? 'Te escucho… ' : 'Habla cuando quieras… ') + Math.floor(seg / 60) + ':' + String(seg % 60).padStart(2, '0');
      if ((hablo && t - ultima > 4000) || t - inicio > 60000 || (!hablo && midiendo() && t - inicio > 12000)) terminar();
    }, 200);
    function terminar(cancelar) { cancelado = !!cancelar; clearInterval(reloj); try { rec.stop(); } catch (_) {} }
    grab = { terminar };
    rec.ondataavailable = (e) => { if (e.data && e.data.size) trozos.push(e.data); };
    rec.onstop = async () => {
      flujo.getTracks().forEach((t) => t.stop()); try { ctx && ctx.close(); } catch (_) {}
      grab = null;
      if (cancelado) { cerrarCapa(); return; }
      const blob = new Blob(trozos, { type: (rec.mimeType || tipo || 'audio/webm').split(';')[0] });
      // Un audio casi vacío no se manda: el servicio de voz puede "inventar" texto con silencio
      if (blob.size < 4000) { cerrarCapa(); alerta('No te escuché. Habla un poco más cerca y vuelve a intentarlo.'); return; }
      capaTexto.textContent = 'Un momento…';
      try { const j = await post('/api/escuchar', blob, true); cerrarCapa(); if (j.ruido) avisarRuido(j.mensaje); else if (j.texto) confirmarDictado(j.texto, true); else alerta('No te entendí. Intenta de nuevo.'); }
      catch (err) { cerrarCapa(); alerta(err.message); }
    };
    rec.start(250);
  }
})();
