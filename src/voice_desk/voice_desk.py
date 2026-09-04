import os
import time
from pathlib import Path
from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, ProgressBar, Static
from desk_core import ROOT, Mutex, choose, jobs, setting, update, start_queue, move, defer, reconcile

STATES = {'waiting':'○ Не выбрано','draft':'☑ Выбрано','deferred':'○ Позже','queued':'◷ В очереди','running':'▶ Работаю','done':'✓ Готово','error':'! Ошибка','interrupted':'! Прервано'}

class Options(ModalScreen):
    BINDINGS=[('escape','back','Назад')]
    def action_back(self):
        self.dismiss(None)
    def on_mount(self):
        self.query_one(Input).focus()
    def compose(self):
        with Vertical(id='dialog'):
            yield Static('WhisperX • говорящие и пословные таймкоды')
            yield Static('Число участников: 0 — определить (1–10), 1 — монолог, либо точное число до 20.')
            yield Input(value='0',type='integer',id='speakers')
            yield Static('Нужен summary.md? Краткое содержание, решения, задачи, идеи, разногласия, уточнения, ссылки, инструменты и материалы. Только по содержанию записи.')
            with Horizontal():
                yield Button('С summary',id='yes',variant='success')
                yield Button('Без summary',id='no')
                yield Button('Назад',id='back')
    def on_button_pressed(self,event):
        if event.button.id=='back':
            self.dismiss(None)
            return
        try:
            count=int(self.query_one(Input).value)
            if not 0<=count<=20:
                raise ValueError()
        except ValueError:
            self.notify('Укажите число от 0 до 20',severity='warning')
            return
        self.dismiss((event.button.id=='yes',count))

class VoiceDesk(App):
    TITLE='Voice Desk • Локальные записи'
    CSS='''
    Screen { background: #101923; }
    #service { height: auto; padding: 1 2; color: #8cdbcb; }
    DataTable { height: 1fr; min-height: 6; margin: 0 2; }
    #details { height: auto; min-height: 4; padding: 1 2; }
    ProgressBar { margin: 0 2; height: 1; }
    #actions { height: auto; padding: 1 2; }
    Horizontal { height: 3; }
    Button { margin-right: 1; }
    #hint { height: auto; padding: 0 2 1 2; color: #9dabb9; }
    Options { align: center middle; background: #000000 60%; }
    #dialog { width: 76; height: auto; padding: 2; border: round #8cdbcb; background: #182636; }
    #dialog Static { height: auto; margin-bottom: 1; }
    #dialog Input { margin-bottom: 1; }
    '''
    BINDINGS=[('q','quit','Закрыть'),('i','inbox','Входящие'),
              ('1',"command('fast')",'Обычная'),('2',"command('whisperx')",'Говорящие'),
              ('space',"command('later')",'Снять'),('ctrl+up',"command('up')",'Выше'),
              ('ctrl+down',"command('down')",'Ниже'),('ctrl+enter',"command('start')",'Запуск'),
              ('h','history','История'),('escape','queue_focus','К списку'),
              ('o',"command('result')",'Результат'),('l',"command('log')",'Журнал')]
    history=False
    def action_queue_focus(self):
        self.query_one(DataTable).focus()
    def action_history(self):
        self.history=not self.history
        self.selected=None
        self.snapshot=None
        self.refresh_queue()
        self.notify('История' if self.history else 'Текущие файлы')
    def action_command(self, name):
        if isinstance(self.screen,Options):
            return
        button=self.query_one('#'+name,Button)
        if not button.disabled:
            button.press()
    selected=None
    snapshot=None
    attention=''
    def compose(self)->ComposeResult:
        yield Header()
        yield Static('',id='service',markup=False)
        yield DataTable(id='queue',cursor_type='row')
        yield Static('Выберите запись в очереди',id='details',markup=False)
        yield ProgressBar(total=100,show_eta=False,id='progress')
        with Vertical(id='actions'):
            with Horizontal():
                yield Button('Обычная',id='fast',variant='primary')
                yield Button('С говорящими',id='whisperx',variant='success')
                yield Button('Позже',id='later')
            with Horizontal():
                yield Button('↑ Выше',id='up')
                yield Button('↓ Ниже',id='down')
                yield Button('Запустить очередь',id='start',variant='warning')
            with Horizontal():
                yield Button('Результаты',id='result')
                yield Button('Журнал',id='log')
                yield Button('Повтор / режим',id='retry')
        yield Static('1. Выберите режим для нужных записей → ☑.  2. Задайте порядок ↑↓.  3. Запустите очередь.\n«Позже» снимает выбор. Остальные записи ждут. Закрытие панели не останавливает работу.',id='hint')
        yield Footer()
    def on_mount(self):
        if not self.is_headless:
            reconcile()
        self.query_one('#hint',Static).update('↑↓ список · 1 обычная · 2 говорящие · Ctrl+↑↓ порядок · Ctrl+Enter запуск\nTab / Shift+Tab — кнопки · Enter — нажать · Esc — к списку · H — история')
        self.query_one(DataTable).add_columns('ID','Запись','Состояние','Режим')
        self.refresh_queue()
        self.query_one(DataTable).focus()
        self.set_interval(1,self.refresh_queue)
    def refresh_queue(self):
        if not self.is_headless:
            attention=setting('attention')
            if attention!=self.attention:
                self.attention=attention
                import ctypes
                kernel=ctypes.WinDLL('kernel32')
                kernel.GetConsoleWindow.restype=ctypes.c_void_p
                window=kernel.GetConsoleWindow()
                if window:
                    user=ctypes.WinDLL('user32')
                    user.ShowWindow.argtypes=[ctypes.c_void_p,ctypes.c_int]
                    user.SetForegroundWindow.argtypes=[ctypes.c_void_p]
                    user.ShowWindow(window,9)
                    user.SetForegroundWindow(window)
                    user.FlashWindow.argtypes=[ctypes.c_void_p,ctypes.c_bool]
                    user.FlashWindow(window,True)
                    setting('ui_window',window)
        rows=[r for r in jobs() if (r['status'] in ('done','missing','superseded'))==self.history]
        STATES.update(missing='Удалён',superseded='Старая версия')
        heartbeat=float(setting('heartbeat') or 0)
        self.query_one('#service',Static).update(setting('message') if time.time()-heartbeat<20 else 'Наблюдатель не отвечает. Запустите Start-VoiceDesk.ps1; очередь сохранена.')
        signature=[(r['id'],r['status'],r['engine'],r['summary'],r['position']) for r in rows]
        table=self.query_one(DataTable)
        if signature!=self.snapshot:
            self.snapshot=signature
            table.clear()
            for row in rows:
                mode=(row['engine'] or '—')+(' + summary' if row['summary'] else '')
                table.add_row(str(row['id']),Text(Path(row['source']).name),STATES.get(row['status'],row['status']),mode,key=str(row['id']))
            if not any(r['id']==self.selected for r in rows) and rows:
                self.selected=next((r['id'] for r in rows if r['status']=='waiting'),rows[0]['id'])
            for index,row in enumerate(rows):
                if row['id']==self.selected:
                    table.move_cursor(row=index)
        self.show_details(rows)
        self.query_one('#start',Button).disabled=not any(r['status']=='draft' for r in rows)
    def on_data_table_row_highlighted(self,event):
        if event.row_key.value:
            self.selected=int(event.row_key.value)
            self.show_details(jobs())
    def show_details(self,rows):
        row=next((r for r in rows if r['id']==self.selected),None)
        if not row:
            self.query_one('#details',Static).update('Нет записей в этом разделе. H — переключить историю и текущие файлы.')
            for button in self.query(Button):
                button.disabled=True
            return
        elapsed=f" • прошло {int((time.time()-row['started'])/60)} мин" if row['status']=='running' and row['started'] else ''
        self.query_one('#details',Static).update(Path(row['source']).name+'\n'+row['stage']+elapsed+('\n'+row['error'] if row['error'] else ''))
        progress=self.query_one(ProgressBar)
        progress.update(total=None if row['status']=='running' and row['progress'] is None else 100,progress=row['progress'] or 0)
        selectable=row['status'] in ('waiting','deferred','error','interrupted','draft')
        for name in ('fast','whisperx'):
            self.query_one('#'+name,Button).disabled=not selectable
        self.query_one('#later',Button).disabled=not (selectable or row['status']=='queued')
        for name in ('up','down'):
            self.query_one('#'+name,Button).disabled=row['status'] not in ('draft','queued')
        self.query_one('#retry',Button).disabled=row['status'] not in ('done','error','interrupted') or not Path(row['source']).is_file()
        self.query_one('#result',Button).disabled=not row['output']
    def on_button_pressed(self,event):
        if event.button.id=='start':
            count=start_queue()
            self.notify(f'Запущено заданий: {count}')
            self.refresh_queue()
            return
        row=next((r for r in jobs() if r['id']==self.selected),None)
        if not row:
            return
        job_id=row['id']
        action=event.button.id
        if action=='fast':
            choose(job_id,'fast')
        elif action=='whisperx':
            def selected(value):
                if value is not None:
                    choose(job_id,'whisperx',value[0],value[1])
                    self.refresh_queue()
            self.push_screen(Options(),selected)
        elif action=='later':
            defer(job_id)
        elif action in ('up','down'):
            move(job_id,-1 if action=='up' else 1)
        elif action=='retry':
            update(job_id,status='waiting',stage='Выберите режим; готовая транскрипция будет использована повторно, если параметры совпадают')
        elif action in ('result','log'):
            target=Path(row['output']) if action=='result' else ROOT/'logs'/f'job-{job_id}.log'
            if target.exists():
                os.startfile(target)
            else:
                self.notify('Файл ещё не создан')
        self.refresh_queue()
    def action_inbox(self):
        os.startfile(ROOT/'incoming')

if __name__=='__main__':
    lock=Mutex('VoiceDeskUI')
    if lock.acquired:
        VoiceDesk().run()
