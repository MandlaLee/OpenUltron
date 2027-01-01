"""OpenUltron Intel native desktop UI — lightweight Tk/AppKit pilot console."""
from __future__ import annotations

import json
import math
import os
import queue
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext

from macos_intel import dc
from macos_model import ModelConfig, ModelError, chat, list_models, plan, safe_automatic_step

BG="#111216"; PANEL="#191b21"; FIELD="#20222a"; LINE="#30323c"; WHITE="#f1f1f5"
MUTED="#a0a3b1"; RED="#ed565f"; GREEN="#66d6a1"; FONT="Helvetica Neue"
STORE=Path.home()/"Library/Application Support/OpenUltron Intel"
PRESETS={
    "Custom endpoint":"",
    "OpenAI":"https://api.openai.com/v1/chat/completions",
    "OpenRouter":"https://openrouter.ai/api/v1/chat/completions",
    "Ollama (local)":"http://localhost:11434/v1/chat/completions",
}

def read_json(path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return fallback

def write_json(path, value):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as handle:
        json.dump(value,handle,ensure_ascii=False,indent=2)
    os.replace(tmp,path)

def frame(parent, color=BG, **kw):
    return tk.Frame(parent,bg=color,**kw)

def label(parent,text="",size=12,color=WHITE,bg=BG,**kw):
    return tk.Label(parent,text=text,font=kw.pop("font",(FONT,size)),fg=color,bg=bg,**kw)

class App:
    def __init__(self, root):
        self.root=root
        self.root.title("OpenUltron Intel")
        self.root.geometry("910x620")
        self.root.minsize(760,540)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW",self.close)
        self.root.bind("<Escape>",lambda _:self.stop())
        self.events=queue.Queue()
        self.stop_flag=threading.Event()
        self.busy=False
        self.closing=False
        self.pending=None
        self.phase=0.0
        self.orb_after=None
        self.mode="Chat"
        raw=read_json(STORE/"settings.json",{})
        if not isinstance(raw,dict): raw={}
        self.endpoint=tk.StringVar(value=raw.get("endpoint",""))
        self.model=tk.StringVar(value=raw.get("model",""))
        self.key=tk.StringVar(value=os.environ.get("ULTRON_MODEL_KEY",""))
        self.provider=tk.StringVar(value=raw.get("provider","Custom endpoint"))
        self.local_history=tk.BooleanVar(value=bool(raw.get("local_history",False)))
        h=read_json(STORE/"chat.json",[]) if self.local_history.get() else []
        self.history=[i for i in h if isinstance(i,dict) and i.get("role") in {"user","assistant"} and isinstance(i.get("content"),str)][-80:] if isinstance(h,list) else []
        self.app_name=tk.StringVar(value="Calculator")
        self.action=tk.StringVar(value="Activate control")
        self.target=tk.StringVar()
        self.value=tk.StringVar()
        self.pin=tk.BooleanVar(value=False)
        self.auto_safe=tk.BooleanVar(value=False)
        self.status=tk.StringVar(value="Ready")
        self.settings_status=tk.StringVar(value="")
        self.permission_text=tk.StringVar(value="Checking native access…")
        self.style()
        self.build()
        self.refresh_apps()
        self.refresh_permission()
        self.navigate("Chat")
        self.pump()
        root.after(350,self.draw_orb)

    def style(self):
        s=ttk.Style(self.root)
        try: s.theme_use("clam")
        except tk.TclError: pass
        s.configure("Dark.TButton",background=FIELD,foreground=WHITE,bordercolor=LINE,
                    lightcolor=FIELD,darkcolor=FIELD,padding=(12,8),font=(FONT,11),relief="flat")
        s.map("Dark.TButton",background=[("active","#30333f"),("disabled","#24262e")],foreground=[("disabled","#717483")])
        s.configure("Accent.TButton",background=RED,foreground="#181214",bordercolor=RED,
                    lightcolor=RED,darkcolor=RED,padding=(12,8),font=(FONT,11,"bold"),relief="flat")
        s.map("Accent.TButton",background=[("active","#ff7a80"),("disabled","#6b4149")])
        s.configure("Dark.TCombobox",fieldbackground=FIELD,background=FIELD,foreground=WHITE,
                    arrowcolor=MUTED,bordercolor=LINE,lightcolor=FIELD,darkcolor=FIELD,padding=6)
        s.map("Dark.TCombobox",fieldbackground=[("readonly",FIELD)],foreground=[("readonly",WHITE)])
        s.configure("Dark.TCheckbutton",background=BG,foreground=WHITE,font=(FONT,11))
        s.map("Dark.TCheckbutton",background=[("active",BG)],foreground=[("active",WHITE)])
        self.root.option_add("*TCombobox*Listbox.background",FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground",WHITE)

    def button(self,parent,text,command,primary=False,**kw):
        return ttk.Button(parent,text=text,command=command,style="Accent.TButton" if primary else "Dark.TButton",**kw)

    def entry(self,parent,var,show=None):
        return tk.Entry(parent,textvariable=var,bg=FIELD,fg=WHITE,insertbackground=WHITE,
             selectbackground="#424657",relief="flat",highlightthickness=1,highlightbackground=LINE,
             highlightcolor=RED,font=(FONT,12),show=show or "")

    def text(self,parent,height=8):
        t=scrolledtext.ScrolledText(parent,height=height,bg=PANEL,fg=WHITE,insertbackground=WHITE,
                 relief="flat",highlightthickness=1,highlightbackground=LINE,wrap="word",
                 font=(FONT,12),padx=12,pady=10,selectbackground="#424657")
        return t

    def log(self,widget,role,body):
        widget.configure(state="normal")
        widget.insert("end",role+"\n","role")
        widget.insert("end",str(body)+"\n\n","body")
        widget.tag_configure("role",foreground=RED if role=="Ultron" else MUTED,font=(FONT,11,"bold"))
        widget.tag_configure("body",foreground=WHITE,font=(FONT,12),spacing2=3)
        widget.configure(state="disabled")
        widget.see("end")

    def build(self):
        header=frame(self.root,PANEL,height=52); header.pack(fill="x")
        header.pack_propagate(False)
        label(header,"OPENULTRON",17,WHITE,PANEL,font=(FONT,17,"bold")).pack(side="left",padx=(18,8),pady=12)
        label(header,"INTEL",10,RED,PANEL,font=(FONT,10,"bold")).pack(side="left",pady=12)
        self.status_label=label(header,"",11,MUTED,PANEL,textvariable=self.status)
        self.status_label.pack(side="right",padx=18)
        main=frame(self.root); main.pack(fill="both",expand=True)
        sidebar=frame(main,PANEL,width=180); sidebar.pack(side="left",fill="y"); sidebar.pack_propagate(False)
        self.orb=tk.Canvas(sidebar,width=154,height=146,bg=PANEL,highlightthickness=0)
        self.orb.pack(pady=(12,6))
        self.nav={}
        for name in ("Chat","Pilot","Model settings"):
            b=self.button(sidebar,name,lambda n=name:self.navigate(n))
            b.pack(fill="x",padx=12,pady=4); self.nav[name]=b
        self.button(sidebar,"Check access",self.refresh_permission).pack(fill="x",padx=12,pady=(20,4))
        label(sidebar,"Native access",10,MUTED,PANEL).pack(anchor="w",padx=14,pady=(18,3))
        label(sidebar,"",10,GREEN,PANEL,textvariable=self.permission_text,wraplength=150,justify="left").pack(anchor="w",padx=14)
        self.button(sidebar,"Stop current task",self.stop).pack(side="bottom",fill="x",padx=12,pady=12)
        self.body=frame(main); self.body.pack(side="left",fill="both",expand=True,padx=18,pady=16)
        self.pages={name:frame(self.body) for name in self.nav}
        self.make_chat(self.pages["Chat"])
        self.make_pilot(self.pages["Pilot"])
        self.make_settings(self.pages["Model settings"])

    def heading(self,p,title,subtitle):
        label(p,title,23,WHITE,font=(FONT,23,"bold")).pack(anchor="w")
        label(p,subtitle,11,MUTED,justify="left",wraplength=635).pack(anchor="w",pady=(4,13))

    def make_chat(self,p):
        self.heading(p,"Chat","Ask a question. Desktop actions are handled separately in Pilot.")
        self.chat_log=self.text(p); self.chat_log.pack(fill="both",expand=True)
        self.chat_log.configure(state="disabled")
        for item in self.history:
            self.log(self.chat_log,"You" if item["role"]=="user" else "Ultron",item["content"])
        if not self.history:
            self.log(self.chat_log,"Ultron","Configure a model to start a conversation. Pilot can inspect local apps without a model.")
        row=frame(p); row.pack(fill="x",pady=(12,0))
        self.chat_input=tk.Text(row,height=3,bg=FIELD,fg=WHITE,insertbackground=WHITE,font=(FONT,12),
                                relief="flat",highlightthickness=1,highlightbackground=LINE,wrap="word",padx=8,pady=8)
        self.chat_input.pack(side="left",fill="x",expand=True)
        self.chat_input.bind("<Command-Return>",lambda _:self.send_chat())
        btn=frame(row); btn.pack(side="right",padx=(8,0),fill="y")
        self.button(btn,"Send",self.send_chat,True).pack(fill="x",pady=(0,6))
        self.button(btn,"Clear",self.clear_chat).pack(fill="x")

    def make_pilot(self,p):
        self.heading(p,"Pilot","Choose a running app. Inspect it locally, or let a configured AI propose steps for your approval.")
        tools=frame(p); tools.pack(fill="x",pady=(0,7))
        self.apps=ttk.Combobox(tools,textvariable=self.app_name,style="Dark.TCombobox")
        self.apps.pack(side="left",fill="x",expand=True)
        self.button(tools,"Refresh",self.refresh_apps).pack(side="left",padx=5)
        self.button(tools,"Open app",self.open_app).pack(side="left",padx=(0,5))
        self.button(tools,"Inspect",self.inspect,True).pack(side="left")
        self.pilot_log=self.text(p,7); self.pilot_log.pack(fill="both",expand=True,pady=(0,7))
        self.pilot_log.configure(state="disabled")
        row=frame(p); row.pack(fill="x",pady=(0,7))
        ttk.Combobox(row,textvariable=self.action,values=("Activate control","Type into field","Press keys","Scroll"),state="readonly",style="Dark.TCombobox",width=16).pack(side="left")
        self.target_entry=self.entry(row,self.target); self.target_entry.pack(side="left",fill="x",expand=True,padx=5,ipady=6)
        self.value_entry=self.entry(row,self.value); self.value_entry.pack(side="left",fill="x",expand=True,ipady=6)
        self.button(row,"Run",self.manual).pack(side="left",padx=(5,0))
        self.action.trace_add("write",lambda *_:self.update_manual())
        self.hint=label(p,"",10,MUTED,justify="left",wraplength=650); self.hint.pack(anchor="w",pady=(0,8))
        self.update_manual()
        taskrow=frame(p); taskrow.pack(fill="x")
        self.task=tk.Text(taskrow,height=2,bg=FIELD,fg=WHITE,insertbackground=WHITE,font=(FONT,12),
                       wrap="word",relief="flat",highlightthickness=1,highlightbackground=LINE,padx=8,pady=6)
        self.task.pack(side="left",fill="x",expand=True)
        self.button(taskrow,"Start AI Pilot",self.start_pilot,True).pack(side="right",padx=(8,0),fill="y")
        ttk.Checkbutton(p,text="Auto-run simple Calculator steps (optional)",variable=self.auto_safe,style="Dark.TCheckbutton").pack(anchor="w",pady=(5,0))
        self.approval=frame(p,PANEL,highlightthickness=1,highlightbackground=RED)
        self.approval_text=label(self.approval,"",11,WHITE,PANEL,wraplength=570,justify="left")
        self.approval_text.pack(anchor="w",padx=10,pady=(8,4))
        approve_row=frame(self.approval,PANEL); approve_row.pack(fill="x",padx=8,pady=(0,8))
        self.button(approve_row,"Approve",lambda:self.answer(True),True).pack(side="left")
        self.button(approve_row,"Cancel task",lambda:self.answer(False)).pack(side="left",padx=6)

    def update_manual(self):
        a=self.action.get()
        info={
            "Activate control":"Enter exact control name in first box (or #number from the most recent inspection).",
            "Type into field":"First box: field name or #number (optional). Second box: text to type.",
            "Press keys":"First box: macOS shortcut, e.g. cmd+s or esc.",
            "Scroll":"First box: up or down. Second box: number of pages (1–5)."
        }
        self.hint.configure(text=info.get(a,""))
        if a in {"Activate control","Press keys"}: self.value_entry.configure(state="disabled")
        else: self.value_entry.configure(state="normal")

    def make_settings(self,p):
        self.heading(p,"Model settings","The assistant uses the endpoint you select. No cloud provider or paid API is enabled automatically.")
        grid=frame(p); grid.pack(fill="x")
        entries=[
            ("Provider",ttk.Combobox(grid,textvariable=self.provider,values=tuple(PRESETS),state="readonly",style="Dark.TCombobox")),
            ("Chat completions URL",self.entry(grid,self.endpoint)),
            ("Model ID",ttk.Combobox(grid,textvariable=self.model,style="Dark.TCombobox")),
            ("API key (session only)",self.entry(grid,self.key,show="•")),
        ]
        self.model_choice=entries[2][1]
        for i,(name,w) in enumerate(entries):
            label(grid,name,11,MUTED).grid(row=i,column=0,sticky="w",pady=7)
            w.grid(row=i,column=1,sticky="ew",padx=(12,0),pady=6,ipady=4)
        grid.columnconfigure(1,weight=1)
        entries[0][1].bind("<<ComboboxSelected>>",lambda _:self.select_preset())
        row=frame(p); row.pack(fill="x",pady=12)
        self.button(row,"Load model list",self.load_model_list).pack(side="left")
        self.button(row,"Save settings",self.save_settings,True).pack(side="left",padx=6)
        self.button(row,"Clear API key",lambda:self.key.set("")).pack(side="left")
        ttk.Checkbutton(p,text="Save chat history locally on this Mac",variable=self.local_history,style="Dark.TCheckbutton",command=self.save_settings).pack(anchor="w",pady=(7,4))
        ttk.Checkbutton(p,text="Keep window above other apps",variable=self.pin,style="Dark.TCheckbutton",command=self.set_pin).pack(anchor="w",pady=3)
        label(p,"API keys are kept only in memory. Local saving stores chat text and model settings, never Pilot observations or keys.",10,MUTED,wraplength=610,justify="left").pack(anchor="w",pady=(12,4))
        label(p,"",11,GREEN,textvariable=self.settings_status,wraplength=610,justify="left").pack(anchor="w",pady=4)

    def set_pin(self):
        self.root.attributes("-topmost",bool(self.pin.get()))

    def select_preset(self):
        url=PRESETS.get(self.provider.get(),"")
        if url: self.endpoint.set(url)
        self.model.set("")
        self.key.set("")
        self.model_choice.configure(values=())

    def config(self,require_model=True):
        return ModelConfig(self.endpoint.get().strip(),self.model.get().strip(),self.key.get().strip()).validate(require_model)

    def save_settings(self):
        if self.endpoint.get().strip():
            try: self.config(False)
            except ModelError as exc:
                self.settings_status.set(str(exc)); return
        try:
            write_json(STORE/"settings.json",{"provider":self.provider.get(),"endpoint":self.endpoint.get().strip(),
                "model":self.model.get().strip(),"local_history":bool(self.local_history.get())})
            self.persist_history()
            self.settings_status.set("Settings saved. API key remains session-only.")
        except OSError:
            self.settings_status.set("Could not save settings. Your configuration is still active in memory.")

    def persist_history(self):
        try:
            if self.local_history.get(): write_json(STORE/"chat.json",self.history[-80:])
            elif (STORE/"chat.json").exists(): (STORE/"chat.json").unlink()
        except OSError: pass

    def clear_chat(self):
        if self.busy: return
        if not messagebox.askyesno("Clear conversation","Clear the current conversation and its local saved copy?",parent=self.root): return
        self.history=[]
        self.persist_history()
        self.chat_log.configure(state="normal"); self.chat_log.delete("1.0","end"); self.chat_log.configure(state="disabled")

    def navigate(self,name):
        if self.pending and name!="Pilot":
            self.status.set("Approve or cancel the pending Pilot action first."); return
        self.mode=name
        for key,p in self.pages.items():
            if key==name: p.pack(fill="both",expand=True)
            else: p.pack_forget()
            self.nav[key].configure(style="Accent.TButton" if key==name else "Dark.TButton")

    def refresh_permission(self):
        if not dc.available():
            self.permission_text.set("Native bindings missing")
        elif dc.permission():
            self.permission_text.set("Accessibility ready")
        else:
            self.permission_text.set("Permission required")
            self.status.set("Enable Accessibility in System Preferences → Privacy.")
        return dc.available() and dc.permission()

    def refresh_apps(self):
        if dc.available():
            try:
                apps=dc.NS.NSWorkspace.sharedWorkspace().runningApplications()
                names=sorted({str(a.localizedName()) for a in apps if a.localizedName() and int(a.activationPolicy())==0
                              and not dc._BLOCKED.search(str(a.localizedName())) and str(a.localizedName()) not in {"Python","OpenUltron Intel"}})
                self.apps.configure(values=names)
            except Exception:
                self.apps.configure(values=())

    def open_app(self):
        """Only launch a named application in response to this direct user action."""
        if self.busy:return
        name=self.app_name.get().strip()
        if not name:return
        if dc._BLOCKED.search(name):
            self.status.set("Sensitive/system applications are not supported by Pilot.");return
        if any(ch in name for ch in ("\n","\r","/","\\")) or name.startswith("-"):
            self.status.set("Enter an application name, not a path or command.");return
        try:
            import subprocess
            result=subprocess.run(["/usr/bin/open","-a",name],capture_output=True,timeout=8)
            self.status.set("Application opened. Inspect its window." if result.returncode==0 else "Application not found.")
            self.root.after(1000,self.refresh_apps)
        except (OSError,subprocess.TimeoutExpired):
            self.status.set("Could not open the application.")

    def draw_orb(self):
        if self.closing: return
        c=self.orb;c.delete("all")
        x,y=77,71
        phase=self.phase
        for radius,col in ((57,"#2b2229"),(49,"#39232c"),(41,"#54292f"),(33,"#80363f"),(25,"#a9454b"),(16,"#e15a64")):
            c.create_oval(x-radius,y-radius,x+radius,y+radius,outline=col,width=1.7)
        for i in range(54):
            a=i*2.399963+phase
            r=8+45*math.sqrt((i+.5)/54)
            dx=math.cos(a)*r;dy=math.sin(a)*r*.83
            q=1.2+(i%3)*.25
            c.create_oval(x+dx-q,y+dy-q,x+dx+q,y+dy+q,fill="#f38b8f" if i%7==0 else "#c64b54",outline="")
        c.create_oval(x-7,y-7,x+7,y+7,fill="#fdb3b0",outline="")
        if self.busy:
            self.phase+=.06
            self.orb_after=self.root.after(110,self.draw_orb)
        else:
            self.orb_after=None

    def begin(self,kind,fn):
        if self.busy:
            self.status.set("A task is already running."); return
        self.busy=True
        self.stop_flag.clear()
        self.status.set(kind)
        if self.orb_after is None: self.draw_orb()
        def work():
            try:
                if dc.available():
                    import objc
                    with objc.autorelease_pool(): fn()
                else: fn()
            except ModelError as exc:
                self.events.put(("error",str(exc)))
            except Exception as exc:
                self.events.put(("error",f"Task failed ({type(exc).__name__}). No further action taken."))
            finally:
                self.events.put(("finished",None))
        threading.Thread(target=work,daemon=True,name="ultron-task").start()

    def pump(self):
        if self.closing: return
        try:
            while True:
                kind,data=self.events.get_nowait()
                if kind=="chat":
                    self.history.append({"role":"assistant","content":data})
                    self.log(self.chat_log,"Ultron",data); self.persist_history()
                elif kind=="pilot":
                    self.log(self.pilot_log,data[0],data[1])
                elif kind=="approval":
                    event,box,prompt=data
                    if self.stop_flag.is_set(): box["ok"]=False;event.set();continue
                    self.navigate("Pilot")
                    self.pending=(event,box)
                    self.approval_text.configure(text=prompt)
                    self.approval.pack(fill="x",pady=(8,0))
                    self.status.set("Waiting for your approval")
                elif kind=="models":
                    self.model_choice.configure(values=data)
                    if data and not self.model.get(): self.model_choice.set(data[0])
                    self.settings_status.set(f"Retrieved {len(data)} model IDs." if data else "Endpoint returned no models.")
                elif kind=="error":
                    self.status.set(data)
                    target=self.chat_log if self.mode=="Chat" else self.pilot_log if self.mode=="Pilot" else None
                    if target: self.log(target,"Error",data)
                    else: self.settings_status.set(data)
                elif kind=="finished":
                    self.busy=False
                    dc.HALT=lambda:False
                    if self.pending: self.answer(False)
                    if self.stop_flag.is_set(): self.status.set("Stopped")
                    elif not self.status.get().startswith(("Task failed","Provider returned","Could not")): self.status.set("Ready")
        except queue.Empty: pass
        self.root.after(80,self.pump)

    def stop(self):
        self.stop_flag.set()
        if self.pending: self.answer(False)
        if self.busy:
            self.status.set("Stopping after current operation…")

    def answer(self,ok):
        if self.pending:
            event,box=self.pending
            box["ok"]=bool(ok)
            self.pending=None
            self.approval.pack_forget()
            if not ok:self.stop_flag.set()
            event.set()
            self.status.set("Executing approved action…" if ok else "Cancelled")

    def ask_worker(self,prompt):
        if self.stop_flag.is_set():return False
        event=threading.Event();box={"ok":False}
        self.events.put(("approval",(event,box,prompt)))
        while not event.wait(.1):
            if self.stop_flag.is_set(): return False
        return box["ok"] and not self.stop_flag.is_set()

    def load_model_list(self):
        try: cfg=self.config(False)
        except ModelError as exc:self.settings_status.set(str(exc));return
        def task():
            models=list_models(cfg)
            if not self.stop_flag.is_set():self.events.put(("models",models))
        self.begin("Connecting to model…",task)

    def send_chat(self):
        if self.busy:return
        text=self.chat_input.get("1.0","end-1c").strip()
        if not text:return
        try:cfg=self.config()
        except ModelError as exc:
            self.status.set(str(exc));self.navigate("Model settings");self.settings_status.set(str(exc));return
        prior=list(self.history)
        self.history.append({"role":"user","content":text})
        self.log(self.chat_log,"You",text);self.persist_history()
        self.chat_input.delete("1.0","end")
        def task():
            result=chat(cfg,prior,text)
            if not self.stop_flag.is_set():self.events.put(("chat",result))
        self.begin("Responding…",task)

    def inspect(self):
        app=self.app_name.get().strip()
        if not app or not self.refresh_permission():return
        def task():
            if self.stop_flag.is_set():return
            result=dc.run("desktop_elements",{"app":app})
            if isinstance(result,dict):
                p=result.get("page",{})
                content=p.get("window","")+"\n"+"\n".join(p.get("elements",[])+p.get("text",[]))
            else:content=str(result)
            self.events.put(("pilot",("Observation",content)))
        self.begin("Inspecting app…",task)

    def perform(self,action,args):
        if self.stop_flag.is_set():return "Stopped."
        result=dc.run(action,args)
        if isinstance(result,dict) and "confirm" in result:
            if not self.ask_worker(result["confirm"]):return "Cancelled."
            if self.stop_flag.is_set():return "Stopped."
            result=dc.execute(result["action"],result["args"])
        return result

    def manual(self):
        if self.busy:return
        app=self.app_name.get().strip()
        if not app or not self.refresh_permission():return
        target=self.target.get().strip();value=self.value.get()
        choice=self.action.get()
        ident={"id":int(target[1:])} if target.startswith("#") and target[1:].isdigit() else {}
        if choice=="Activate control":
            if not target:return
            action="desktop_click";args={"app":app,**(ident or {"name":target})}
        elif choice=="Type into field":
            if not value:return
            action="desktop_type";args={"app":app,"text":value,**(ident or ({"field":target} if target else {}))}
        elif choice=="Press keys":
            if not target:return
            action="desktop_keys";args={"app":app,"keys":target}
        else:
            if target not in {"up","down"}:self.status.set("Enter up or down.");return
            try:steps=int(value or 1)
            except ValueError:self.status.set("Enter a page count of 1–5.");return
            action="desktop_scroll";args={"app":app,"direction":target,"steps":max(1,min(5,steps))}
        def task():
            dc.HALT=self.stop_flag.is_set
            result=self.perform(action,args)
            self.events.put(("pilot",("Action",str(result))))
        self.begin("Executing manual action…",task)

    def watch_escape(self,finished):
        if not dc.available():return
        try:
            import objc
            with objc.autorelease_pool():
                last=0.0;was_down=dc.escape_down()
                while not finished.wait(.06) and not self.stop_flag.is_set():
                    now=time.monotonic();held=dc.escape_down()
                    if held and not was_down:
                        if last and now-last < 1.0:
                            self.stop_flag.set()
                            self.events.put(("pilot",("Stopped","Escape pressed twice.")))
                            return
                        last=now
                    was_down=held
        except Exception:
            # Stop button remains available if OS key-state polling is unavailable.
            return

    def start_pilot(self):
        if self.busy:return
        app=self.app_name.get().strip();task=self.task.get("1.0","end-1c").strip()
        if not app or not task or not self.refresh_permission():return
        try:cfg=self.config()
        except ModelError as exc:
            self.navigate("Model settings");self.settings_status.set(str(exc));return
        automatic=bool(self.auto_safe.get())
        msg="Simple verified Calculator actions can run automatically; approve all other steps." if automatic else "You approve every proposed action."
        if not messagebox.askyesno("Start AI Pilot",
             f"Send your task and the selected app's visible Accessibility labels to {cfg.origin}?\n\n"
             "Pilot is limited to this app. "+msg+" Don't use private windows.",
             parent=self.root):return
        def worker():
            dc.HALT=self.stop_flag.is_set
            finished=threading.Event()
            threading.Thread(target=self.watch_escape,args=(finished,),daemon=True).start()
            try:run_steps()
            finally:finished.set()
        def run_steps():
            history=[]
            for step in range(12):
                if self.stop_flag.is_set():break
                page=dc.run("desktop_elements",{"app":app})
                if not isinstance(page,dict):
                    self.events.put(("pilot",("Stopped",str(page))));break
                self.events.put(("pilot",("Observation",page["page"].get("window","")+"\n"+ "\n".join(page["page"].get("text",[])))))
                action,args=plan(cfg,task,page,history)
                if self.stop_flag.is_set():break
                if action=="done":
                    self.events.put(("pilot",("Planner result",args["message"])));break
                prompt=f"Step {step+1} · {action.removeprefix('desktop_')}\n"+json.dumps(args,ensure_ascii=False)
                self.events.put(("pilot",("Proposed",prompt)))
                if automatic and safe_automatic_step(app,action,args,page):
                    self.events.put(("pilot",("Automatic","Verified low-risk Calculator control.")))
                elif not self.ask_worker(prompt):break
                result=self.perform(action,{"app":app,**args})
                self.events.put(("pilot",("Action",str(result))))
                history.append({"action":action,"result":str(result)[:500]})
                if isinstance(result,str) and result.startswith(("I can't","I couldn't","I stopped","Cancelled","Stopped")):break
                time.sleep(.25)
            else:self.events.put(("pilot",("Stopped","Step limit reached; start a new task to continue.")))
        self.begin("Planning task…",worker)

    def close(self):
        self.closing=True
        self.stop()
        self.persist_history()
        self.root.destroy()

def main():
    global STORE
    smoke="--smoke-test" in os.sys.argv
    if smoke:
        import tempfile
        temp=tempfile.TemporaryDirectory(prefix="ultron-gui-smoke-")
        STORE=Path(temp.name)
    root=tk.Tk()
    app=App(root)
    # Finder launches a Python-backed GUI; explicitly bring the new window forward.
    root.deiconify()
    root.lift()
    try:
        if dc.available():dc.NS.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
    except Exception:pass
    if smoke:
        def check():
            assert len(app.pages)==3
            app.navigate("Pilot");root.update_idletasks()
            assert app.pilot_log.winfo_width()>100
            app.navigate("Model settings");root.update_idletasks()
            assert app.model_choice.winfo_width()>100
            app.navigate("Chat");root.update_idletasks()
            assert app.chat_log.winfo_width()>100
            print("GUI smoke test: all 3 pages created and navigated",flush=True)
            app.close()
        root.after(400,check)
    root.mainloop()
    if smoke:temp.cleanup()

if __name__=="__main__":main()
