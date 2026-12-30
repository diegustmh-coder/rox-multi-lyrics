// ==UserScript==
// @name         Musixmatch: guardar letra .lrc
// @namespace    https://github.com/diegustmh-coder/rox-multi-lyrics
// @version      1.1.1
// @description  Guarda la letra sincronizada de la canción que tienes abierta. Solo lee lo que la página ya cargó.
// @match        https://www.musixmatch.com/*
// @run-at       document-start
// @grant        none
// @license      MIT
// @downloadURL  https://github.com/diegustmh-coder/rox-multi-lyrics/raw/main/extras/musixmatch-guardar-lrc.user.js
// @updateURL    https://github.com/diegustmh-coder/rox-multi-lyrics/raw/main/extras/musixmatch-guardar-lrc.user.js
// ==/UserScript==

(function () {
	"use strict";

	// Al reproducir, la página puede pedir ella misma los tiempos: se guarda lo que recibe, por canción.
	const oidas = new Map();
	function oir(direccion, leer) {
		try {
			const u = new URL(String(direccion), location.href);
			if (!u.pathname.endsWith("/track.subtitle.get")) return;
			const ids = ["commontrack_id", "track_id"].filter((k) => u.searchParams.get(k)).map((k) => k + u.searchParams.get(k));
			if (!ids.length) return;
			Promise.resolve(leer()).then((r) => {
				const cuerpo = JSON.parse((typeof r === "string" ? JSON.parse(r) : r).message.body.subtitle.subtitle_body);
				if (Array.isArray(cuerpo)) ids.forEach((id) => oidas.set(id, cuerpo));
			}).catch(() => {});
		} catch (e) {}
	}
	const pedir = window.fetch;
	window.fetch = function (que, ...resto) {
		const espera = pedir.call(this, que, ...resto);
		espera.then((r) => oir((que && que.url) || que, () => r.clone().text())).catch(() => {});
		return espera;
	};
	const abrir = XMLHttpRequest.prototype.open;
	XMLHttpRequest.prototype.open = function (metodo, direccion, ...resto) {
		this.addEventListener("load", () => oir(direccion, () => (this.responseType === "json" ? this.response : this.responseText)));
		return abrir.call(this, metodo, direccion, ...resto);
	};

	const pagina = () => decodeURIComponent(location.pathname);

	// Al entrar directo, los datos vienen en el HTML; al pasar de una canción a otra, en el router.
	function candidatos() {
		const lista = [];
		try {
			const r = window.next.router;
			lista.push(r.components[r.route].props.pageProps);
		} catch (e) {}
		try {
			lista.push(JSON.parse(document.getElementById("__NEXT_DATA__").textContent).props.pageProps);
		} catch (e) {}
		return lista;
	}

	// Solo vale si es la canción de esta dirección: nunca la letra de la anterior.
	function cancion() {
		for (const p of candidatos()) {
			const d = p && p.data && p.data.trackInfo && p.data.trackInfo.data;
			const id = d && d.track && d.track.vanityId;
			if (id && (pagina() + "/").includes("/" + decodeURIComponent(id) + "/")) return d;
		}
		return null;
	}

	const dos = (n) => String(n).padStart(2, "0");
	const limpio = (t) => String(t || "").replace(/\s+/g, " ").trim();

	function lineas(d) {
		// Unas canciones traen la lista seguida; otras, repartida en estrofas y coros.
		const todas = Array.isArray(d.subtitle) && d.subtitle.length ? d.subtitle
			: (d.trackStructureList || []).flatMap((parte) => (parte && parte.lines) || []);
		const conTiempo = (l) => l && l.time && Number.isFinite(l.time.total);
		const oida = oidas.get("commontrack_id" + d.track.commonTrackId) || oidas.get("track_id" + d.track.id) || [];
		return (todas.some(conTiempo) ? todas : oida)
			.filter(conTiempo)
			.sort((a, b) => a.time.total - b.time.total);
	}

	function lrc(d) {
		const seg = Math.round((d.songLength || 0) / 1000);
		const cabeza = [["ti", d.track.name], ["ar", d.track.artistName], ["al", d.track.albumName],
			["length", seg ? `${dos(Math.floor(seg / 60))}:${dos(seg % 60)}` : ""]]
			.filter(([, v]) => v).map(([k, v]) => `[${k}:${limpio(v)}]`);
		const cuerpo = lineas(d).map((l) => {
			const c = Math.round(l.time.total * 100);
			return `[${dos(Math.floor(c / 6000))}:${dos(Math.floor(c / 100) % 60)}.${dos(c % 100)}]${limpio(l.text)}`;
		});
		return [...cabeza, ...cuerpo].join("\n") + "\n";
	}

	const caja = document.createElement("div");
	Object.assign(caja.style, {
		position: "fixed", right: "16px", bottom: "96px", zIndex: 2147483647, display: "none", gap: "8px",
		alignItems: "center", padding: "10px 12px", borderRadius: "12px", background: "#1f1f1f", color: "#fff",
		font: "14px Arial, sans-serif", boxShadow: "0 2px 12px rgba(0,0,0,.5)",
	});
	const texto = document.createElement("span");
	const boton = (nombre, hacer) => {
		const b = document.createElement("button");
		b.textContent = nombre;
		Object.assign(b.style, {
			border: 0, borderRadius: "8px", padding: "8px 12px", cursor: "pointer", background: "#ff5630", color: "#fff",
		});
		b.addEventListener("click", hacer);
		return b;
	};

	let aviso = 0;
	function avisar(t) {
		texto.textContent = t;
		aviso = Date.now() + 3000;
	}

	const bajar = boton("Descargar .lrc", () => {
		const d = cancion();
		if (!d) return;
		const url = URL.createObjectURL(new Blob([lrc(d)], { type: "text/plain;charset=utf-8" }));
		const a = document.createElement("a");
		a.href = url;
		a.download = `${d.track.artistName} - ${d.track.name}`.replace(/[\\/:*?"<>|\u0000-\u001F]/g, "").trim() + ".lrc";
		document.body.appendChild(a);
		a.click();
		a.remove();
		setTimeout(() => URL.revokeObjectURL(url), 5000);
		avisar("Descargada");
	});
	const copiar = boton("Copiar", async () => {
		const d = cancion();
		if (!d) return;
		try {
			await navigator.clipboard.writeText(lrc(d));
			avisar("Copiada");
		} catch (e) {
			avisar("El navegador no dejó copiar");
		}
	});
	const recargar = boton("Recargar", () => location.reload());
	caja.append(texto, bajar, copiar, recargar);

	function revisar() {
		const enCancion = /\/(lyrics|letras|paroles|testo|songtext)\/[^/]+\/[^/]+/.test(pagina());
		caja.style.display = enCancion ? "flex" : "none";
		if (!enCancion) return;
		const d = cancion();
		const n = d ? lineas(d).length : 0;
		bajar.style.display = copiar.style.display = n ? "" : "none";
		recargar.style.display = d ? "none" : "";
		if (Date.now() < aviso) return;
		const s = d ? Math.round((d.songLength || 0) / 1000) : 0;
		texto.textContent = !d ? "Recarga para leer la letra"
			: n ? `${n} líneas${s ? ` · dura ${Math.floor(s / 60)}:${dos(s % 60)}` : ""}` : (d.track.hasSync ? "Dale a reproducir para cargar los tiempos" : "Sin letra sincronizada");
	}
	function empezar() {
		document.body.appendChild(caja);
		revisar();
		setInterval(revisar, 1000);
	}
	if (document.body && document.readyState !== "loading") empezar();
	else document.addEventListener("DOMContentLoaded", empezar);
})();
