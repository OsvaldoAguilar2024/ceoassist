// Cloudflare Worker "ceoassist": pasa oatech.com.co/ceoassist* a la app en Railway.
// La raíz de oatech.com.co (la web de OA Tech) no pasa por aquí: la ruta del Worker es solo oatech.com.co/ceoassist*
const ORIGEN = 'https://web-production-7d6fe09d.up.railway.app';

export default {
  async fetch(request) {
    const url = new URL(request.url);
    const destino = new URL(url.pathname + url.search, ORIGEN);
    const pedido = new Request(destino, request);
    pedido.headers.set('X-Forwarded-Host', url.host);
    pedido.headers.set('X-Forwarded-Proto', 'https');
    return fetch(pedido, { redirect: 'manual' });
  },
};
