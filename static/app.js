// Menú lateral en pantallas pequeñas
document.querySelectorAll('[data-menu]').forEach(boton => {
  boton.addEventListener('click', () => document.body.classList.toggle('menu-abierto'));
});

// Los avisos desaparecen solos después de unos segundos
document.querySelectorAll('.toast').forEach(aviso => {
  setTimeout(() => aviso.classList.add('fuera'), 5000);
  aviso.addEventListener('click', () => aviso.classList.add('fuera'));
});

// Capa de espera mientras responde el modelo, y evita el doble envío
document.querySelectorAll('form[data-cargando]').forEach(formulario => {
  formulario.addEventListener('submit', () => {
    const capa = document.getElementById('cargando');
    capa.querySelector('p').textContent = formulario.dataset.cargando;
    capa.classList.add('visible');
    formulario.querySelectorAll('button').forEach(b => b.disabled = true);
  });
});
// Si el usuario vuelve con "atrás", se limpia la capa
window.addEventListener('pageshow', () => {
  document.getElementById('cargando')?.classList.remove('visible');
  document.querySelectorAll('form[data-cargando] button').forEach(b => b.disabled = false);
});

// Ideas de ejemplo que rellenan la descripción
document.querySelectorAll('[data-idea]').forEach(boton => {
  boton.addEventListener('click', () => {
    const campo = document.getElementById('prompt');
    campo.value = boton.dataset.idea;
    campo.dispatchEvent(new Event('input'));
    campo.focus();
  });
});

document.querySelectorAll('[data-contador]').forEach(campo => {
  const salida = document.getElementById(campo.dataset.contador);
  const pintar = () => salida.textContent = `${campo.value.length} / ${campo.maxLength}`;
  campo.addEventListener('input', pintar);
  pintar();
});

// Visor para ver la imagen en grande
const visor = document.getElementById('visor');
if (visor) {
  document.querySelectorAll('[data-ampliar]').forEach(img => {
    img.addEventListener('click', () => {
      visor.querySelector('img').src = img.src;
      visor.querySelector('p').textContent = img.alt;
      visor.showModal();
    });
  });
  visor.addEventListener('click', () => visor.close());
}

document.querySelectorAll('[data-ver-clave]').forEach(boton => {
  boton.addEventListener('click', () => {
    const campo = document.getElementById('clave');
    campo.type = campo.type === 'password' ? 'text' : 'password';
  });
});

// Elegir un perfil de prueba llena el formulario de ingreso
document.querySelectorAll('[data-usuario]').forEach(boton => {
  boton.addEventListener('click', () => {
    document.getElementById('usuario').value = boton.dataset.usuario;
    document.getElementById('clave').value = boton.dataset.clave;
  });
});

// Muestra junto al mensaje las características que se van a agregar
function pintarNotas() {
  for (const grupo of ['estilo', 'formato']) {
    const chip = document.getElementById(`chip-${grupo}`);
    const marcado = document.querySelector(`input[name="${grupo}"]:checked`);
    if (!chip || !marcado) continue;
    chip.hidden = marcado.value === chip.dataset.vacio;
    chip.textContent = `${grupo === 'estilo' ? 'Estilo' : 'Formato'}: ${marcado.dataset.nombre}  ✕`;
  }
  const rotulo = document.getElementById('rotulo-notas');
  if (rotulo) rotulo.hidden = [...document.querySelectorAll('[data-quitar]')].every(c => c.hidden);
}
// La ✕ de cada etiqueta deja esa característica sin enviar
document.querySelectorAll('[data-quitar]').forEach(chip => {
  chip.addEventListener('click', () => {
    document.querySelector(`input[name="${chip.dataset.quitar}"][value="${chip.dataset.vacio}"]`).checked = true;
    pintarNotas();
  });
});
document.querySelectorAll('input[name="estilo"], input[name="formato"]').forEach(r => r.addEventListener('change', pintarNotas));
pintarNotas();

const hilo = document.getElementById('hilo');
if (hilo) hilo.scrollTop = hilo.scrollHeight;
