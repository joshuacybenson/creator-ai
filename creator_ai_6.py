# CREATOR AI 6.0 — all-in-one offline-first prototype
# Run in Google Colab or locally. In Colab, mount Google Drive first for persistent storage.
import os, sqlite3, hashlib, secrets, datetime
from pathlib import Path
import gradio as gr

DB_PATH = os.environ.get('CREATOR_AI_DB', '/content/creator_ai.db')
Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)

def db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
            salt TEXT NOT NULL, password_hash TEXT NOT NULL,
            display_name TEXT DEFAULT '', bio TEXT DEFAULT '', created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS projects(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL,
            title TEXT NOT NULL, tool TEXT NOT NULL, content TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS history(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL,
            tool TEXT NOT NULL, prompt TEXT NOT NULL, response TEXT NOT NULL, created_at TEXT NOT NULL);
        ''')
init_db()

def now(): return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 200_000).hex()
    return salt, digest

def register(username, password):
    username = (username or '').strip()
    if len(username) < 3 or len(password or '') < 6:
        return 'Use a username with at least 3 characters and a password with at least 6 characters.'
    salt, digest = hash_password(password)
    try:
        with db() as con:
            con.execute('INSERT INTO users(username,salt,password_hash,created_at) VALUES(?,?,?,?)',
                        (username, salt, digest, now()))
        return 'Account created. You can now log in.'
    except sqlite3.IntegrityError:
        return 'That username already exists. Choose another.'

def login(username, password):
    username = (username or '').strip()
    with db() as con:
        row = con.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
    if not row: return 'Username or password is incorrect.', None, '', ''
    _, digest = hash_password(password or '', row['salt'])
    if not secrets.compare_digest(digest, row['password_hash']):
        return 'Username or password is incorrect.', None, '', ''
    return f"Welcome, {row['display_name'] or username}!", username, row['display_name'] or username, row['bio'] or ''

def profile_save(username, display_name, bio):
    if not username: return 'Please log in first.'
    with db() as con:
        con.execute('UPDATE users SET display_name=?, bio=? WHERE username=?',
                    ((display_name or '').strip(), (bio or '').strip(), username))
    return 'Profile saved.'

def save_project(username, title, tool, content):
    if not username: return 'Please log in to save projects.'
    if not (title or '').strip() or not (content or '').strip(): return 'Enter a project title and some content first.'
    with db() as con:
        con.execute('INSERT INTO projects(username,title,tool,content,updated_at) VALUES(?,?,?,?,?)',
                    (username, title.strip(), tool, content, now()))
    return 'Project saved successfully.'

def project_rows(username):
    if not username: return []
    with db() as con:
        rows = con.execute('SELECT id,title,tool,updated_at FROM projects WHERE username=? ORDER BY id DESC',
                           (username,)).fetchall()
    return [[r['id'], r['title'], r['tool'], r['updated_at']] for r in rows]

def open_project(username, project_id):
    if not username: return 'Please log in first.', ''
    try: pid = int(project_id)
    except: return 'Enter a valid Project ID.', ''
    with db() as con:
        row = con.execute('SELECT * FROM projects WHERE id=? AND username=?', (pid, username)).fetchone()
    if not row: return 'Project not found.', ''
    return f"Opened: {row['title']} ({row['tool']})", row['content']

def update_project(username, project_id, title, tool, content):
    if not username: return 'Please log in first.'
    try: pid = int(project_id)
    except: return 'Enter a valid Project ID.'
    with db() as con:
        cur = con.execute('UPDATE projects SET title=?,tool=?,content=?,updated_at=? WHERE id=? AND username=?',
                          (title, tool, content, now(), pid, username))
    return 'Project updated.' if cur.rowcount else 'Project not found.'

def delete_project(username, project_id):
    if not username: return 'Please log in first.'
    try: pid = int(project_id)
    except: return 'Enter a valid Project ID.'
    with db() as con:
        cur = con.execute('DELETE FROM projects WHERE id=? AND username=?', (pid, username))
    return 'Project deleted.' if cur.rowcount else 'Project not found.'

def log_history(username, tool, prompt, response):
    if username:
        with db() as con:
            con.execute('INSERT INTO history(username,tool,prompt,response,created_at) VALUES(?,?,?,?,?)',
                        (username, tool, prompt, response, now()))

def get_history(username):
    if not username: return []
    with db() as con:
        rows = con.execute('SELECT created_at,tool,prompt,response FROM history WHERE username=? ORDER BY id DESC LIMIT 50',
                           (username,)).fetchall()
    return [[r['created_at'], r['tool'], r['prompt'][:100], r['response'][:160]] for r in rows]

def demo_chat(message, history, username):
    if not message or not message.strip(): return '', history, 'Type a message first.'
    answer = ('Creator AI demo mode: I received your message. Real AI responses are not connected yet because '
              'your API account currently has no credits. You can still use the project tools to draft, edit, '
              'and save your work. When API access is available, this chat can be connected to an AI model.')
    history = (history or []) + [{'role':'user','content':message}, {'role':'assistant','content':answer}]
    log_history(username, 'AI Chat', message, answer)
    return '', history, 'Demo response added to chat.'

def make_image_prompt(subject, style, ratio, details, username):
    if not (subject or '').strip(): return 'Describe the image you want first.'
    prompt = f'Create an image of {subject.strip()}. Style: {style}. Aspect ratio: {ratio}.'
    if (details or '').strip(): prompt += f' Additional details: {details.strip()}.'
    prompt += ' High quality, clear composition, thoughtful lighting, no unwanted text.'
    log_history(username, 'Image Studio', subject, prompt)
    return prompt

def make_story(idea, genre, audience, length, characters, username):
    if not (idea or '').strip(): return 'Enter a story idea first.'
    name = (characters or '').strip() or 'a determined main character'
    result = f'''# {idea.strip()}\n\n**Genre:** {genre}  \n**Audience:** {audience}  \n**Target length:** {length}\n\n## Main character\n{name}\n\n## Story draft\n\n### Beginning\nIntroduce {name} and the world they live in. Show what they want most and what is preventing them from achieving it.\n\n### The challenge\nAn unexpected event disrupts their ordinary life. They must make a difficult choice, and the consequences become increasingly serious.\n\n### The turning point\nThe main character discovers that success will require courage, learning, and help from others. A major obstacle tests their values.\n\n### Ending\nResolve the central conflict in a satisfying way. Show how the character has changed and leave the audience with a memorable final thought.\n\n## Next step\nReplace this outline with your scenes and dialogue, then save the finished draft in Project Library.\n\n*This is a structured starter draft, not an AI-generated finished story.*'''
    log_history(username, 'Story Creator', idea, result)
    return result

def make_code(task, language, level, username):
    if not (task or '').strip(): return '# Describe what you want the code to do.'
    templates = {
      'Python': f'# {task}\n# Starter template — add your program logic below.\ndef main():\n    # TODO: implement: {task}\n    print("Your program is ready to be completed.")\n\nif __name__ == "__main__":\n    main()\n',
      'JavaScript': f'// {task}\n// Starter template — add your program logic below.\nfunction main() {{\n  // TODO: implement: {task}\n  console.log("Your program is ready to be completed.");\n}}\nmain();\n',
      'HTML': f'<!doctype html>\n<html lang="en">\n<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{task[:60]}</title></head>\n<body><main><h1>{task}</h1><p>Starter page — customize this content.</p></main></body>\n</html>\n',
      'CSS': f'/* Styles for: {task} */\n:root {{ font-family: Arial, sans-serif; }}\nbody {{ margin: 0; padding: 2rem; }}\n/* TODO: add component styles */\n',
      'SQL': f'-- Database starter for: {task}\n-- TODO: define the required tables and queries.\nSELECT \'Add your query here\' AS message;\n'
    }
    result = templates.get(language, templates['Python'])
    log_history(username, 'Coding Studio', task, result)
    return result

def make_video(topic, platform, duration, mood, audience, username):
    if not (topic or '').strip(): return 'Enter a video topic first.'
    result = f'''# Video plan: {topic}\n\n**Platform:** {platform}  \n**Duration:** {duration}  \n**Mood:** {mood}\n\n## Hook\nOpen with a surprising question or striking visual connected to {topic}.\n\n## Storyboard\n| Scene | Visual | Voice-over / dialogue | On-screen text |\n|---|---|---|---|\n| 1 | Strong opening shot | Introduce the central idea | A short hook |\n| 2 | Show the context | Explain why it matters | Key context |\n| 3 | Demonstrate the main point | Give the most useful information | Main takeaway |\n| 4 | Show an example or turning point | Make the message memorable | Example |\n| 5 | Closing shot | Summarize and invite engagement | Follow / comment / subscribe |\n\n## Production checklist\n- Record or source visuals for each scene.\n- Record narration and add captions.\n- Add music only when you have the rights to use it.\n- Export in the correct aspect ratio for the platform.\n\n*This creates a script and storyboard plan; it does not render a finished video file.*'''
    log_history(username, 'Video Studio', topic, result)
    return result

def voice_note_info(audio, username):
    if audio is None: return 'Record or upload an audio file. This prototype can accept the file, but speech transcription and AI voice replies are not connected.'
    log_history(username, 'Voice AI', 'Audio uploaded', 'Audio file received. Transcription is not connected in offline demo mode.')
    return 'Audio received. This prototype does not yet transcribe or generate speech. Connect a speech service when API access is available.'

def export_content(content):
    if not content or not content.strip(): return None
    path = '/content/creator_ai_export.txt'
    with open(path, 'w', encoding='utf-8') as f: f.write(content)
    return path

CSS = '''
.gradio-container {max-width: 1250px !important; background: #0b0815 !important; color: #f5f0ff !important;}
body {background: #0b0815 !important;}
.block, .gr-panel, .gr-box {border-color: #35234f !important;}
button.primary {background: linear-gradient(90deg,#7c3aed,#a855f7) !important; border:0 !important;}
h1,h2,h3 {color:#eadcff !important;}
'''

with gr.Blocks(title='Creator AI 6.0') as app:
    current_user = gr.State(None)
    gr.Markdown('# ✨ CREATOR AI 6.0\n### Your all-in-one creative workspace')
    gr.Markdown('**Offline-first prototype:** project saving and drafting tools work. Live AI, image generation, transcription and video rendering need connected services.')
    with gr.Tab('🔐 Account'):
        gr.Markdown('Create an account or log in. Use a unique demo password; do not reuse an important password.')
        with gr.Row():
            with gr.Column():
                gr.Markdown('### Register')
                reg_user = gr.Textbox(label='New username')
                reg_pass = gr.Textbox(label='New password', type='password')
                reg_btn = gr.Button('Create account', variant='primary')
                reg_msg = gr.Markdown()
            with gr.Column():
                gr.Markdown('### Login')
                login_user = gr.Textbox(label='Username')
                login_pass = gr.Textbox(label='Password', type='password')
                login_btn = gr.Button('Log in', variant='primary')
                login_msg = gr.Markdown()
        logged_user = gr.Textbox(label='Logged-in username', interactive=False)
        with gr.Accordion('My profile', open=False):
            display_name = gr.Textbox(label='Display name')
            bio = gr.Textbox(label='Short bio', lines=3)
            profile_btn = gr.Button('Save profile')
            profile_msg = gr.Markdown()
    with gr.Tab('💬 AI Chat'):
        gr.Markdown('### Chat workspace\nResponses are demo replies until a live AI model is connected.')
        chatbot = gr.Chatbot(height=390)
        with gr.Row():
            chat_input = gr.Textbox(label='Your message', placeholder='Ask Creator AI something...', scale=5)
            chat_send = gr.Button('Send', variant='primary', scale=1)
        chat_status = gr.Markdown()
    with gr.Tab('🎨 Image Studio'):
        gr.Markdown('### Image prompt builder\nBuild a detailed prompt to use with an image-generation service.')
        img_subject = gr.Textbox(label='What should the image show?', lines=2)
        with gr.Row():
            img_style = gr.Dropdown(['Photorealistic','3D animation','Anime','Digital painting','Cinematic','Watercolor','Minimalist','Comic book'], value='Cinematic', label='Style')
            img_ratio = gr.Dropdown(['1:1','16:9','9:16','4:3','3:2'], value='16:9', label='Aspect ratio')
        img_details = gr.Textbox(label='Extra details', lines=3)
        img_btn = gr.Button('Build image prompt', variant='primary')
        img_output = gr.Textbox(label='Your image prompt', lines=5)
    with gr.Tab('📖 Story Creator'):
        gr.Markdown('### Story workshop\nCreate a structured outline to develop into a complete story.')
        story_idea = gr.Textbox(label='Story title or idea', lines=2)
        with gr.Row():
            story_genre = gr.Dropdown(['Adventure','Drama','Comedy','Christian inspirational','Fantasy','Mystery','Science fiction',"Children's story"], value='Adventure', label='Genre')
            story_audience = gr.Dropdown(['Children','Teenagers','Adults','All ages'], value='All ages', label='Audience')
            story_length = gr.Dropdown(['Short story','5-minute story','10-minute story','Episode / chapter','Feature-length outline'], value='Short story', label='Length')
        story_chars = gr.Textbox(label='Main character(s)', placeholder='Names and brief descriptions')
        story_btn = gr.Button('Create story draft', variant='primary')
        story_output = gr.Textbox(label='Editable story draft', lines=18)
    with gr.Tab('💻 Coding Studio'):
        gr.Markdown('### Coding workspace\nCreates starter code you can edit. It does not automatically run or debug code.')
        code_task = gr.Textbox(label='What do you want to build?', lines=3)
        with gr.Row():
            code_lang = gr.Dropdown(['Python','JavaScript','HTML','CSS','SQL'], value='Python', label='Language')
            code_level = gr.Dropdown(['Beginner','Intermediate','Advanced'], value='Beginner', label='Level')
        code_btn = gr.Button('Create starter code', variant='primary')
        code_output = gr.Code(label='Editable code', language='python', lines=18)
    with gr.Tab('🎬 Video Studio'):
        gr.Markdown('### Video script and storyboard builder\nCreates a production plan, not a rendered video.')
        video_topic = gr.Textbox(label='Video topic or message', lines=2)
        with gr.Row():
            video_platform = gr.Dropdown(['YouTube','TikTok','Instagram Reels','Facebook','Presentation'], value='YouTube', label='Platform')
            video_duration = gr.Dropdown(['30 seconds','1 minute','3 minutes','5 minutes','10 minutes'], value='3 minutes', label='Duration')
            video_mood = gr.Dropdown(['Educational','Inspirational','Funny','Dramatic','Documentary'], value='Educational', label='Mood')
            video_audience = gr.Dropdown(['General audience','Children','Teenagers','Adults','Professional audience'], value='General audience', label='Audience')
        video_btn = gr.Button('Create video plan', variant='primary')
        video_output = gr.Textbox(label='Video script and storyboard', lines=18)
    with gr.Tab('🎙️ Voice AI'):
        gr.Markdown('### Voice workspace\nUpload or record audio. Transcription and generated speech are not connected in this offline version.')
        audio_input = gr.Audio(sources=['microphone','upload'], type='filepath', label='Record or upload audio')
        voice_btn = gr.Button('Process voice note', variant='primary')
        voice_output = gr.Markdown()
    with gr.Tab('📁 Project Library'):
        gr.Markdown('### Save and manage your work')
        project_title = gr.Textbox(label='Project title')
        project_tool = gr.Dropdown(['AI Chat','Image Studio','Story Creator','Coding Studio','Video Studio','Voice AI','Other'], value='Story Creator', label='Tool')
        project_content = gr.Textbox(label='Project content', lines=12)
        with gr.Row():
            save_btn = gr.Button('Save new project', variant='primary')
            refresh_btn = gr.Button('Refresh my projects')
        project_msg = gr.Markdown()
        projects_table = gr.Dataframe(headers=['ID','Title','Tool','Updated'], datatype=['number','str','str','str'], interactive=False)
        with gr.Row():
            project_id = gr.Textbox(label='Project ID')
            open_btn = gr.Button('Open')
            update_btn = gr.Button('Update')
            delete_btn = gr.Button('Delete', variant='stop')
        library_status = gr.Markdown()
        export_btn = gr.Button('Export current content as TXT')
        export_file = gr.File(label='Download project')
    with gr.Tab('🕘 History'):
        gr.Markdown('### Recent activity')
        history_btn = gr.Button('Refresh history')
        history_table = gr.Dataframe(headers=['Date','Tool','Prompt','Result'], interactive=False)

    reg_btn.click(register, [reg_user, reg_pass], reg_msg)
    def do_login(u, p):
        msg, user, dn, b = login(u, p)
        return msg, user, user or '', dn, b
    login_btn.click(do_login, [login_user, login_pass], [login_msg, current_user, logged_user, display_name, bio])
    profile_btn.click(profile_save, [current_user, display_name, bio], profile_msg)
    chat_send.click(demo_chat, [chat_input, chatbot, current_user], [chat_input, chatbot, chat_status])
    chat_input.submit(demo_chat, [chat_input, chatbot, current_user], [chat_input, chatbot, chat_status])
    img_btn.click(make_image_prompt, [img_subject, img_style, img_ratio, img_details, current_user], img_output)
    story_btn.click(make_story, [story_idea, story_genre, story_audience, story_length, story_chars, current_user], story_output)
    code_btn.click(make_code, [code_task, code_lang, code_level, current_user], code_output)
    video_btn.click(make_video, [video_topic, video_platform, video_duration, video_mood, video_audience, current_user], video_output)
    voice_btn.click(voice_note_info, [audio_input, current_user], voice_output)
    save_btn.click(save_project, [current_user, project_title, project_tool, project_content], project_msg)
    refresh_btn.click(project_rows, current_user, projects_table)
    open_btn.click(open_project, [current_user, project_id], [library_status, project_content])
    update_btn.click(update_project, [current_user, project_id, project_title, project_tool, project_content], library_status)
    delete_btn.click(delete_project, [current_user, project_id], library_status)
    export_btn.click(export_content, project_content, export_file)
    history_btn.click(get_history, current_user, history_table)


app.launch(
    server_name="0.0.0.0",
    server_port=int(os.environ.get("PORT", "10000")),
    share=False,
    theme=gr.themes.Soft(
        primary_hue="purple",
        secondary_hue="violet"
    ),
    css=CSS
)
