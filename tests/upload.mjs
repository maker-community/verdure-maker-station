/* Exercise the publish form's file and drag handlers with a deterministic canvas double. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {test} from 'node:test';

function setup() {
    const element = () => ({
        events: {}, dataset:{}, classList:{add(){},toggle(){}}, focus(){},
        addEventListener(k,f){ this.events[k]=f; },
        removeEventListener(k){delete this.events[k];},
        setAttribute(k,v){this[k]=v;}, getAttribute(k){return this[k];}, removeAttribute(k){delete this[k];}
    });
    const root=element(), form=element(), button=element(), ui={};
    for (const key of ['input','#preview','output','.photo-drop','.photo-symbol','.photo-prompt','.undo-photo','#photo-help'])
        ui[key]=element();
    const input=ui.input;
    Object.defineProperty(input,'value',{set(v){if(!v)this.files=[];}});
    ui['.photo-prompt'].firstElementChild={};
    ui['#preview'].src='/media/1/thumb';
    ui['#photo-help'].dataset.enhanced='instructions';
    root.dataset=new Proxy({},{get:(_,key)=>key});
    root.closest=()=>form;
    form.querySelector=()=>button;
    root.querySelector=k=>ui[k];
    let closed=0;
    class DataTransfer {
        files=[];
        items={add:f=>this.files.push(f)};
    }
    class Canvas {
        getContext(){return {drawImage(){}};}
        toBlob(callback,type,quality){callback(new Blob([new Uint8Array(quality>.85?1400000:900000)],{type}));}
    }
    const window=Object.assign(element(),{DataTransfer,createImageBitmap:async f=>{
        if (!f.size) throw Error();
        return {width:4000,height:3000,close(){closed++;}};
    }});
    vm.runInNewContext(readFileSync(new URL('../Web/wwwroot/upload.js',import.meta.url),'utf8'), {
        window, DataTransfer,createImageBitmap:window.createImageBitmap, URL, File,HTMLCanvasElement:Canvas,
        document:{documentElement:{lang:'zh-CN'}, querySelector:()=>root, createElement:()=>new Canvas()}
    });
    return {root,form,ui,button,input,closed:()=>closed};
}

test('compression blocks submit, produces a WebP, undo restores existing cover',async ()=>{
    const {root,form,ui,button,input,closed}=setup();
    input.files=[{type:'image/jpeg',size:3500000}];
    const task=input.events.change();
    assert.equal(root['aria-busy'],'true');
    assert.equal(button.disabled,true);
    let blocked=false;
    form.events.submit({preventDefault(){blocked=true;}});
    assert.equal(blocked,true);
    await task;
    assert.equal(input.files[0].type,'image/webp');
    assert.equal(input.files[0].size,900000);
    assert.equal(button.disabled,false);
    assert.equal(closed(),1);
    assert.match(ui.output.textContent,/compressed.*1920 × 1440/);
    assert.match(ui['#preview'].src,/^blob:/);
    ui['.undo-photo'].events.click();
    assert.equal(input.files.length,0);
    assert.equal(ui['#preview'].src,'/media/1/thumb');
    assert.equal(ui['.undo-photo'].hidden,true);
});

test('drop validates file count, format, size and failed decode before accepting a new image',async ()=>{
    const {ui,input}=setup();
    const drop=async files=>{
        ui['.photo-drop'].events.drop({preventDefault(){},dataTransfer:{files}});
        await new Promise(r=>setImmediate(r));
        return ui.output.textContent;
    };
    const png={type:'image/png',size:1024};
    assert.equal(await drop([png,png]),'many');
    assert.equal(await drop([{type:'application/pdf'}]),'format');
    assert.equal(await drop([{...png,size:21*1024**2}]),'size');
    assert.equal(await drop([{...png,size:0}]),'decode');
    assert.equal(input.files.length,0);
    assert.match(await drop([png]),/^ready/);
    assert.equal(input.files[0].name,'cover.webp');
    ui['.undo-photo'].events.click();
});
