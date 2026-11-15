/* SAGS (HTMX) — scripts mínimos de interface.
   A lógica de negócio e a renderização continuam no servidor (Django + HTMX);
   aqui ficam só comportamentos que no React são estado local de componente
   (abrir/fechar menus, toasts, destaque da célula selecionada). */
(function () {
  'use strict';

  /* ---------- Toasts (mesmo markup/CSS do ToastContext do React) ---------- */
  var DURACAO_MS = 4500;

  function iconeToast(tipo) {
    var tpl = document.getElementById('tpl-toast-icones');
    if (!tpl) return '';
    var alvo = tpl.content.querySelector('[data-tipo="' + tipo + '"]');
    return alvo ? alvo.innerHTML : '';
  }

  function removerToast(el) {
    if (el && el.parentNode) el.parentNode.removeChild(el);
  }

  function configurarToast(el) {
    if (el.getAttribute('data-pronto')) return;
    el.setAttribute('data-pronto', '1');
    var fechar = el.querySelector('.toast-close');
    if (fechar) fechar.addEventListener('click', function () { removerToast(el); });
    setTimeout(function () { removerToast(el); }, DURACAO_MS);
  }

  window.sagsToast = function (mensagem, tipo) {
    var pilha = document.getElementById('toast-stack');
    if (!pilha) return;
    tipo = tipo || 'sucesso';
    var el = document.createElement('div');
    el.className = 'toast toast-' + tipo;
    el.innerHTML = iconeToast(tipo) + '<p></p>' +
      '<button class="toast-close" type="button" aria-label="Fechar aviso">' + iconeToast('fechar') + '</button>';
    el.querySelector('p').textContent = mensagem;
    pilha.appendChild(el);
    configurarToast(el);
  };

  /* Toasts renderizados pelo servidor (Django messages). Com hx-boost a página troca sem recarregar,
     então também precisam ser configurados depois de cada troca. */
  function configurarToastsPendentes() {
    document.querySelectorAll('#toast-stack .toast').forEach(configurarToast);
  }
  configurarToastsPendentes();

  /* ---------- Modal (#modal) ---------- */
  window.fecharModal = function () {
    var modal = document.getElementById('modal');
    if (modal) modal.innerHTML = '';
    document.querySelectorAll('.hg-slot.is-selecionado').forEach(function (s) {
      s.classList.remove('is-selecionado');
    });
  };

  window.fecharModalNoFundo = function (evento) {
    if (evento.target === evento.currentTarget) window.fecharModal();
  };

  /* ---------- Menus: fecham ao clicar fora (mousedown, como no React) ---------- */
  document.addEventListener('mousedown', function (evento) {
    var painel = document.getElementById('user-menu-painel');
    if (painel && !evento.target.closest('.user-menu')) painel.classList.remove('is-aberto');
    document.querySelectorAll('.admin-select.is-aberto').forEach(function (sel) {
      if (!sel.contains(evento.target)) sel.classList.remove('is-aberto');
    });
  });

  /* ---------- Grade da sala: realce da célula escolhida ---------- */
  window.selecionarSlot = function (botao) {
    document.querySelectorAll('.hg-slot.is-selecionado').forEach(function (s) {
      s.classList.remove('is-selecionado');
    });
    botao.classList.add('is-selecionado');
  };

  /* ---------- Modal de reserva: habilita o botão quando o formulário é válido ---------- */
  window.validarReserva = function () {
    var form = document.getElementById('reserva-form');
    if (!form) return;
    var botao = document.getElementById('reserva-enviar');
    var tipo = form.querySelector('[name="tipo"]').value;
    var valido;
    if (tipo === 'fixa') {
      valido = ['codigo_materia', 'nome_materia', 'professor_responsavel'].every(function (n) {
        return form.querySelector('[name="' + n + '"]').value.trim();
      });
    } else {
      var motivo = form.querySelector('[name="motivo"]').value.trim();
      var data = form.querySelector('[name="data"]').value;
      var erroAntecedencia = form.querySelector('#reserva-aviso[data-bloqueado]');
      valido = Boolean(motivo && data && !erroAntecedencia);
    }
    botao.disabled = !valido;
  };

  document.body.addEventListener('input', function (e) {
    if (e.target.closest && e.target.closest('#reserva-form')) window.validarReserva();
  });
  document.body.addEventListener('htmx:afterSwap', function () {
    window.validarReserva();
  });
  /* O aviso de antecedência é trocado com outerHTML: nesse caso o afterSwap não chega ao body,
     então revalidamos quando a requisição do campo termina (o aviso novo já está no DOM). */
  document.body.addEventListener('htmx:afterRequest', function () {
    setTimeout(window.validarReserva, 30);
  });

  /* Confirmação com motivo obrigatório (equivalente ao ConfirmDialog do React) */
  window.validarMotivo = function (campo) {
    var form = campo.closest('form');
    var botao = form.querySelector('[data-requer-motivo]');
    if (botao) botao.disabled = campo.value.trim().length === 0;
  };

  /* Toast disparado pelo servidor via cabeçalho HX-Trigger: {"sagsToast": {"mensagem": "...", "tipo": "info"}} */
  document.body.addEventListener('sagsToast', function (e) {
    if (e.detail && e.detail.mensagem) window.sagsToast(e.detail.mensagem, e.detail.tipo);
  });

  document.body.addEventListener('gfAtualizar', function () {
    htmx.trigger('#gf-form', 'change');
  });

  /* Grade fixa: remove a linha (sempre sobra ao menos uma) e recalcula a contagem */
  window.removerLinhaGf = function (botao) {
    var corpo = document.getElementById('gf-linhas');
    var linha = botao.closest('tr');
    if (corpo.querySelectorAll('tr').length > 1) {
      linha.parentNode.removeChild(linha);
      htmx.trigger('#gf-form', 'change');
    }
  };

  /* ---------- Navegação com hx-boost (troca do <body> sem recarregar a página) ---------- */
  document.body.addEventListener('htmx:afterSettle', configurarToastsPendentes);

  /* O <body> em si não é trocado, então o menu mobile (classe no body) precisa fechar
     ao navegar, como acontecia quando a página recarregava. */
  document.body.addEventListener('htmx:pushedIntoHistory', function () {
    document.body.classList.remove('mobile-nav-aberto');
  });

  /* Voltar/avançar restaura um retrato do <body>: descarta toasts e modal que estavam abertos nele. */
  document.body.addEventListener('htmx:historyRestore', function () {
    document.body.classList.remove('mobile-nav-aberto');
    document.querySelectorAll('#toast-stack .toast').forEach(removerToast);
    window.fecharModal();
  });

  /* Erros de requisição do HTMX viram toast de aviso */
  document.body.addEventListener('htmx:responseError', function (e) {
    var status = e.detail.xhr && e.detail.xhr.status;
    window.sagsToast(status === 403 ? 'Você não tem permissão para essa ação.' : 'Erro inesperado ao falar com o servidor.', 'aviso');
  });
})();
