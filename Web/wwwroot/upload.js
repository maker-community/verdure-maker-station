// Only loaded on the publish page. Keep a native file input for browsers without JS.
const picker = document.querySelector('[data-photo-picker]');
if (picker) {
    const form = picker.closest('form');
    const warn = e => { e.preventDefault(); e.returnValue = true; };
    const dirty = () => window.addEventListener('beforeunload', warn);
    form.addEventListener('input', dirty);
    form.addEventListener('submit', event => {
        if (picker.getAttribute('aria-busy') === 'true') event.preventDefault();
        else window.removeEventListener('beforeunload', warn);
    });
    if (window.createImageBitmap && window.DataTransfer && HTMLCanvasElement.prototype.toBlob)
        enhance(picker, form, dirty);
}

function enhance(root, form, dirty) {
    const get = selector => root.querySelector(selector);
    const input = get('input'), preview = get('#preview'), status = get('output');
    const zone = get('.photo-drop'), icon = get('.photo-symbol'), prompt = get('.photo-prompt');
    const undo = get('.undo-photo'), help = get('#photo-help');
    const submit = form.querySelector('button[type=submit]');
    const original = preview.getAttribute('src');
    const t = root.dataset;
    let url;
    const kb = bytes => Math.ceil(bytes/1024).toLocaleString(document.documentElement.lang)+' KB';
    function show(src) {
        if (url && src !== url) { URL.revokeObjectURL(url); url = undefined; }
        if (src) preview.src = src;
        else preview.removeAttribute('src');
        preview.hidden = !src;
        icon.hidden = !!src;
        prompt.firstElementChild.textContent = src ? t.change : t.choose;
        undo.hidden = !url;
    }
    function reset(error = '') {
        input.value = '';
        show(original);
        status.classList.toggle('photo-error', !!error);
        status.textContent = error || (original ? t.current : '');
    }
    root.classList.add('enhanced');
    help.textContent = help.dataset.enhanced;
    prompt.hidden = false;
    show(original);
    undo.addEventListener('click', () => { reset(); input.focus(); });
    input.addEventListener('change', () => select(Array.from(input.files)));
    for (const kind of ['dragenter','dragover','dragleave','drop']) {
        zone.addEventListener(kind, e => {
            e.preventDefault();
            zone.classList.toggle('over', !input.disabled && (kind === 'dragenter' || kind === 'dragover'));
            if (kind === 'drop' && !input.disabled) select(Array.from(e.dataTransfer.files));
        });
    }

    async function select(files) {
        if (input.disabled) return;
        reset();
        if (!files.length) return;
        if (files.length !== 1) return reset(t.many);
        const file = files[0];
        if (!/^image\/(jpeg|png|webp)$/.test(file.type)) return reset(t.format);
        if (file.size > 20 * 1024 ** 2) return reset(t.size);
        dirty();
        root.setAttribute('aria-busy','true');
        input.disabled = submit.disabled = undo.disabled = true;
        status.textContent = t.wait;
        let bitmap;
        try {
            bitmap = await createImageBitmap(file, {imageOrientation:'from-image'});
            const canvas = document.createElement('canvas');
            const scale = Math.min(1,1920 / Math.max(bitmap.width,bitmap.height));
            canvas.width = Math.max(1,Math.round(bitmap.width*scale));
            canvas.height = Math.max(1,Math.round(bitmap.height*scale));
            canvas.getContext('2d').drawImage(bitmap,0,0,canvas.width,canvas.height);
            const encode = quality => new Promise(resolve => canvas.toBlob(resolve,'image/webp',quality));
            let blob = await encode(.9);
            if (blob?.size > 1200000) blob = await encode(.82);
            if (!blob?.size || blob.size > 6291456) return reset(t.large);
            const transfer = new DataTransfer();
            transfer.items.add(new File([blob],blob.type === 'image/webp' ? 'cover.webp' : 'cover.png',{type:blob.type}));
            input.files = transfer.files;
            if (input.files.length !== 1) return reset(t.error);
            url = URL.createObjectURL(blob);
            show(url);
            const summary = blob.size < file.size
                ? t.compressed+' · '+kb(file.size)+' → '+kb(blob.size)
                : t.ready+' · '+kb(blob.size);
            status.textContent = summary+' · '+canvas.width+' × '+canvas.height;
        } catch {
            reset(bitmap ? t.error : t.decode);
        } finally {
            bitmap?.close();
            root.setAttribute('aria-busy','false');
            input.disabled = submit.disabled = undo.disabled = false;
        }
    }
}
