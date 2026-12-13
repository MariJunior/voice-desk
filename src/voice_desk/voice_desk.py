import os
import json
import time
from pathlib import Path
from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, ProgressBar, Static, Select
from asr_profiles import PROFILES

MODEL_LABELS = {
    'gigaam-quality': ('GigaAM v4 RNN-T', 'Для русско-английских встреч и терминов. Основной выбор для качества; Silero VAD и нативные таймкоды.'),
    'gigaam-fast': ('GigaAM v4 CTC', 'Для быстрого русско-английского черновика. Silero VAD; качество сравнивайте на своей записи.'),
    'whisper-turbo': ('Whisper turbo', 'Для других языков и смешанной речи. Автоопределение языка; на нашем коротком CPU-тесте медленнее GigaAM.'),
    'whisper-medium': ('Whisper medium', 'Проверенный резервный вариант. Медленнее; язык берётся из config.json (сейчас русский).'),
    'whisper-small': ('Whisper small', 'Лёгкий черновик с меньшими требованиями к памяти. Больше ошибок в именах и специальных терминах.'),
}
from desk_core import ROOT, Mutex, add_url_import, choose, jobs, job_title, setting, start_queue, move, defer, reconcile, resume, reset_mode, url_imports

STATES = {'waiting':'○ Не выбрано','draft':'☑ Выбрано','deferred':'○ Позже','queued':'◷ В очереди','running':'▶ Работаю','done':'✓ Готово','error':'! Ошибка','interrupted':'! Прервано'}

class Options(ModalScreen):
    def __init__(self, engine='whisperx', job=None):
        super().__init__()
        self.engine=engine
        self.job=job or {}
        config_path=ROOT/'asr-config.json'
        config=json.loads(config_path.read_text(encoding='utf-8-sig')) if config_path.exists() else {}
        self.profile=self.job.get('asr_profile') or config.get('modes',{}).get(engine,'whisper-medium')
        summary_path=ROOT/'summary-config.json'
        summary_config=json.loads(summary_path.read_text(encoding='utf-8-sig')) if summary_path.exists() else {}
        self.summary_model=self.job.get('summary_model') or summary_config.get('model','qwen3.5:9b')
    BINDINGS=[('escape','back','Назад')]
    def action_back(self):
        self.dismiss(None)
    def on_mount(self):
        self.query_one('#asr-model',Select).focus()
        self.query_one('#speakers').display=self.engine=='whisperx'
        self.query_one('#speakers-label').display=self.engine=='whisperx'
        self.update_recommendation()
    def update_recommendation(self):
        value=self.query_one('#asr-model',Select).value
        self.query_one('#model-help',Static).update(MODEL_LABELS.get(value,('', 'Выберите модель'))[1])
    def on_select_changed(self,event):
        if event.select.id=='asr-model':
            self.update_recommendation()
    def compose(self):
        with VerticalScroll(id='dialog'):
            yield Static('Модель и обработка • '+('с говорящими' if self.engine=='whisperx' else 'без определения говорящих'))
            yield Select([(label[0],key) for key,label in MODEL_LABELS.items()],value=self.profile,allow_blank=False,id='asr-model')
            yield Static('',id='model-help',markup=False)
            yield Static('Число участников: 0 — определить (1–10), 1 — монолог, либо точное число до 20.',id='speakers-label')
            yield Input(value=str(self.job.get('speakers') or 0),type='integer',id='speakers')
            yield Static('Нужен summary.md? Краткое содержание, решения, задачи, идеи, разногласия, уточнения, ссылки, инструменты и материалы. Только по содержанию записи.')
            yield Select([('Qwen 3.5 9B • подробнее, заметно медленнее на CPU','qwen3.5:9b'),('Qwen 3.5 4B • быстрее и легче, больше упрощений','qwen3.5:4b')],value=self.summary_model,allow_blank=False,id='summary-model')
            yield Static('↑↓ и Enter — выбрать модель; Tab — следующее поле; Shift+Tab — назад; Esc — отмена.')
            with Horizontal():
                yield Button('С summary',id='yes',variant='success')
                yield Button('Без summary',id='no')
                yield Button('Назад',id='back')
    def on_button_pressed(self,event):
        if event.button.id=='back':
            self.dismiss(None)
            return
        try:
            count=int(self.query_one(Input).value) if self.engine=='whisperx' else 0
            if not 0<=count<=20:
                raise ValueError()
        except ValueError:
            self.notify('Укажите число от 0 до 20',severity='warning')
            return
        self.dismiss((event.button.id=='yes',count,self.query_one('#asr-model',Select).value,self.query_one('#summary-model',Select).value))

class UrlDialog(ModalScreen):
    BINDINGS=[('escape','back','Назад')]
    def action_back(self):
        self.dismiss(None)
    def compose(self):
        with Vertical(id='url-dialog'):
            yield Static('Добавить одно видео по ссылке')
            yield Static('Voice Desk скачает только лучшую аудиодорожку. Плейлисты намеренно не поддерживаются.')
            yield Input(placeholder='https://…',id='url-input')
            with Horizontal():
                yield Button('Добавить',id='url-add',variant='success')
                yield Button('Отмена',id='url-cancel')
    def on_mount(self):
        self.query_one('#url-input',Input).focus()
    def submit(self):
        value=self.query_one('#url-input',Input).value.strip()
        if not value:
            self.notify('Вставьте ссылку',severity='warning')
            return
        self.dismiss(value)
    def on_input_submitted(self,event):
        self.submit()
    def on_button_pressed(self,event):
        if event.button.id=='url-add':
            self.submit()
        else:
            self.dismiss(None)

class VoiceDesk(App):
    TITLE='Voice Desk • Локальные записи'
    CSS='''
    Screen { background: #101923; }
    #service { height: auto; padding: 1 2; color: #8cdbcb; }
    #downloads { height: auto; padding: 0 2 1 2; color: #e5c07b; }
    DataTable { height: 1fr; min-height: 6; margin: 0 2; }
    #details { height: auto; min-height: 4; padding: 1 2; }
    ProgressBar { margin: 0 2; height: 1; }
    #actions { height: auto; padding: 1 2; }
    Horizontal { height: 3; }
    Button { margin-right: 1; }
    #hint { height: auto; padding: 0 2 1 2; color: #9dabb9; }
    Options, UrlDialog { align: center middle; background: #000000 60%; }
    #dialog, #url-dialog { width: 84; max-width: 95%; height: auto; max-height: 95%; padding: 1 2; border: round #8cdbcb; background: #182636; }
    #dialog Static, #url-dialog Static { height: auto; margin-bottom: 1; }
    #dialog Input, #url-dialog Input { margin-bottom: 1; }
    '''
    BINDINGS=[('q','quit','Закрыть'),('i','inbox','Входящие'),
              ('1',"command('fast')",'Обычная'),('2',"command('whisperx')",'Говорящие'),
              ('space',"command('later')",'Снять'),('ctrl+up',"command('up')",'Выше'),
              ('ctrl+down',"command('down')",'Ниже'),('ctrl+enter',"command('start')",'Запуск'),
              ('h','history','История'),('escape','queue_focus','К списку'),
              ('u',"command('url')",'Ссылка'),
              ('o',"command('result')",'Результат'),('l',"command('log')",'Журнал'),
              ('r',"command('resume')",'Продолжить'),('m',"command('mode')",'Режим')]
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
        if isinstance(self.screen,(Options,UrlDialog)):
            return
        button=self.query_one('#'+name,Button)
        if not button.disabled:
            button.press()
    selected=None
    snapshot=None
    attention=''
    restart_request=''
    def compose(self)->ComposeResult:
        yield Header()
        yield Static('',id='service',markup=False)
        yield Static('',id='downloads',markup=False)
        yield DataTable(id='queue',cursor_type='row')
        yield Static('Выберите запись в очереди',id='details',markup=False)
        yield ProgressBar(total=100,show_eta=False,id='progress')
        with Vertical(id='actions'):
            with Horizontal():
                yield Button('Добавить ссылку',id='url',variant='primary')
                yield Button('Открыть входящие',id='inbox')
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
                yield Button('Продолжить',id='resume',variant='warning')
                yield Button('Сменить режим',id='mode')
        yield Static('1. Выберите режим для нужных записей → ☑.  2. Задайте порядок ↑↓.  3. Запустите очередь.\n«Позже» снимает выбор. Остальные записи ждут. Закрытие панели не останавливает работу.',id='hint')
        yield Footer()
    def on_mount(self):
        self.restart_request=setting('ui_restart')
        setting('ui_pid',os.getpid())
        if not self.is_headless:
            reconcile()
        self.query_one('#hint',Static).update('↑↓ список · U добавить URL · 1 обычная · 2 говорящие · Ctrl+↑↓ порядок · Ctrl+Enter запуск\nR — продолжить после сбоя · M — сменить режим · O — результаты · L — журнал · H — история')
        self.query_one(DataTable).add_columns('ID','Запись','Состояние','Режим')
        self.refresh_queue()
        self.query_one(DataTable).focus()
        self.set_interval(1,self.refresh_queue)
    def on_unmount(self):
        setting('ui_pid','')
    def refresh_queue(self):
        if not self.is_headless:
            restart_request=setting('ui_restart')
            if restart_request and restart_request!=self.restart_request:
                self.exit()
                return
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
        self.refresh_downloads()
        signature=[(r['id'],r['status'],r['engine'],r['summary'],r['position'],r.get('source_title'),r.get('asr_profile'),r.get('summary_model')) for r in rows]
        table=self.query_one(DataTable)
        if signature!=self.snapshot:
            self.snapshot=signature
            table.clear()
            for row in rows:
                profile=row.get('asr_profile')
                mode=MODEL_LABELS.get(profile,(row['engine'] or '—',))[0]
                if row['engine']=='whisperx': mode+=' • говорящие'
                if row['summary']: mode+=' + '+(row.get('summary_model') or 'summary')
                table.add_row(str(row['id']),Text(job_title(row)),STATES.get(row['status'],row['status']),mode,key=str(row['id']))
            if not any(r['id']==self.selected for r in rows) and rows:
                self.selected=next((r['id'] for r in rows if r['status']=='waiting'),rows[0]['id'])
            for index,row in enumerate(rows):
                if row['id']==self.selected:
                    table.move_cursor(row=index)
        self.show_details(rows)
        self.query_one('#start',Button).disabled=not any(r['status']=='draft' for r in rows)
    def refresh_downloads(self):
        rows=url_imports(5)
        visible=[row for row in rows if row['status']!='done' or time.time()-row['updated']<60]
        lines=[]
        labels={'queued':'◷ ожидает','probing':'⌕ проверка','downloading':'↓ загрузка','done':'✓ добавлено','error':'! ошибка','interrupted':'! прервано'}
        for row in visible:
            title=row['title'] or row['url']
            percent=f" {row['progress']:.0f}%" if row['progress'] is not None else ''
            lines.append(f"URL {row['id']} • {labels.get(row['status'],row['status'])}{percent} • {title}")
            if row['error']:
                lines.append('  '+row['error']+' Повтор: U и та же ссылка.')
        widget=self.query_one('#downloads',Static)
        widget.update('\n'.join(lines))
        widget.display=bool(lines)
    def on_data_table_row_highlighted(self,event):
        if event.row_key.value:
            self.selected=int(event.row_key.value)
            self.show_details(jobs())
    def show_details(self,rows):
        row=next((r for r in rows if r['id']==self.selected),None)
        if not row:
            self.query_one('#details',Static).update('Нет записей в этом разделе. H — переключить историю и текущие файлы.')
            for name in ('fast','whisperx','later','up','down','start','result','log','resume','mode'):
                self.query_one('#'+name,Button).disabled=True
            return
        elapsed=f" • прошло {int((time.time()-row['started'])/60)} мин" if row['status']=='running' and row['started'] else ''
        origin=('\n'+row['origin_url']) if row.get('origin_url') else ''
        self.query_one('#details',Static).update(job_title(row)+origin+'\n'+row['stage']+elapsed+('\n'+row['error'] if row['error'] else ''))
        progress=self.query_one(ProgressBar)
        progress.update(total=None if row['status']=='running' and row['progress'] is None else 100,progress=row['progress'] or 0)
        selectable=row['status'] in ('waiting','deferred','draft')
        for name in ('fast','whisperx'):
            self.query_one('#'+name,Button).disabled=not selectable
        self.query_one('#later',Button).disabled=not (selectable or row['status']=='queued')
        for name in ('up','down'):
            self.query_one('#'+name,Button).disabled=row['status'] not in ('draft','queued')
        self.query_one('#resume',Button).disabled=row['status'] not in ('error','interrupted') or not Path(row['source']).is_file()
        self.query_one('#mode',Button).disabled=row['status'] not in ('done','error','interrupted') or not Path(row['source']).is_file()
        self.query_one('#result',Button).disabled=not row['output']
    def on_button_pressed(self,event):
        if event.button.id=='url':
            def submitted(value):
                if value is None:
                    return
                try:
                    import_id,status=add_url_import(value)
                    message='Уже импортировано' if status=='done' else 'Ссылка добавлена; загружается только аудиодорожка'
                    self.notify(f'URL {import_id}: {message}')
                    self.refresh_downloads()
                except Exception as exc:
                    self.notify(str(exc),severity='error')
            self.push_screen(UrlDialog(),submitted)
            return
        if event.button.id=='inbox':
            self.action_inbox()
            return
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
        if action in ('fast','whisperx'):
            def selected(value):
                if value is not None:
                    choose(job_id,action,value[0],value[1],value[2],value[3])
                    self.refresh_queue()
            self.push_screen(Options(action,row),selected)
        elif action=='later':
            defer(job_id)
        elif action in ('up','down'):
            move(job_id,-1 if action=='up' else 1)
        elif action=='resume':
            try:
                resume(job_id)
                self.notify('Задача поставлена в очередь с прежними настройками')
            except Exception as exc:
                self.notify(str(exc),severity='error')
        elif action=='mode':
            reset_mode(job_id)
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
