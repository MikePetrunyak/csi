'use strict';

// Единое управление фокусом и закрытием обоих окон.
function setupDialog(kind, onOpen, onClose) {
    const card = document.getElementById(kind + '-card');
    const modal = document.getElementById(kind + '-modal');
    const close = document.getElementById('close-' + kind + '-modal');
    const background = document.querySelectorAll('body > header, body > main');

    function hide() {
        onClose();
        modal.classList.remove('active');
        modal.hidden = true;
        document.body.style.overflow = '';
        background.forEach(element => { element.inert = false; });
        card.focus();
    }

    card.addEventListener('click', () => {
        background.forEach(element => { element.inert = true; });
        document.body.style.overflow = 'hidden';
        modal.hidden = false;
        modal.classList.add('active');
        close.focus();
        onOpen();
    });
    close.addEventListener('click', hide);
    modal.addEventListener('click', event => {
        if (event.target === modal) hide();
    });
    modal.addEventListener('keydown', event => {
        if (event.key === 'Escape') hide();
        if (event.key !== 'Tab') return;
        const items = [...modal.querySelectorAll('button, select, input, [tabindex="0"], summary')]
            .filter(item => item.getClientRects().length && !item.disabled);
        const first = items[0];
        const last = items[items.length - 1];
        if (event.shiftKey && event.target === first || !event.shiftKey && event.target === last) {
            event.preventDefault();
            (event.shiftKey ? last : first).focus();
        }
    });
}

function syncDivisionCards(form) {
    for (const card of form.querySelectorAll('.csi-division-card')) {
        const selected = card.querySelector('input').checked;
        card.classList.toggle('is-selected', selected);
        if (selected) card.scrollIntoView({block: 'nearest', inline: 'nearest'});
    }
}
