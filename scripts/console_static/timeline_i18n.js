/* Studio 07 English layer.
 * Studio 07 markup, timeline_app.js and the side-panel power box are written in Russian. When the console
 * language is not "ru", this layer rewrites visible Russian UI text (text nodes, title/placeholder/aria-label,
 * confirm/prompt) inside ROOTS to English and restores the original on switch back. Project data stays as is:
 * a string without a dictionary or pattern match is left untouched. */
(() => {
  "use strict";
  const ROOTS = ["#tab-sequence", ".side-foot"];
  const ATTRS = ["title", "placeholder", "aria-label"];
  const CYR = /[А-Яа-яЁё]/;

  const EXACT = {
    // header and toolbar
    "07 · Монтажная студия": "07 · Editing studio",
    "Проект": "Project",
    "Открыть другой проект": "Open another project",
    "Создать новый проект": "Create a new project",
    "+ Новый": "+ New",
    "Название ролика": "Video title",
    "Название проекта": "Project title",
    "Формат": "Format",
    "Соотношение сторон кадра": "Frame aspect ratio",
    "1:1 квадрат": "1:1 square",
    "Качество": "Quality",
    "Кадр/с": "FPS",
    "Отменить (Ctrl+Z)": "Undo (Ctrl+Z)",
    "Повторить (Ctrl+Shift+Z)": "Redo (Ctrl+Shift+Z)",
    "Где считаются тяжёлые задачи — меняется слева в панели": "Where heavy jobs run — change it in the left panel",
    "Бесплатная видеокарта в облаке (Google Colab) для тяжёлых задач": "Free cloud GPU (Google Colab) for heavy jobs",
    "выкл": "off",
    "GPU-воркер (Colab)": "GPU worker (Colab)",
    "Закрыть": "Close",
    "Открой": "Open",
    "в Google Colab (Файл → Загрузить блокнот).": "in Google Colab (File → Upload notebook).",
    "Среда выполнения → Сменить среду →": "Runtime → Change runtime type →",
    ", потом «Выполнить всё».": ", then “Run all”.",
    "Скопируй сюда строки": "Copy the lines",
    "и": "and",
    "из последней ячейки.": "from the last cell here.",
    "токен из Colab": "token from Colab",
    "Подключить и проверить": "Connect and check",
    "Проверить связь": "Check connection",
    "Отключить": "Disconnect",
    "Токен хранится в диспетчере учётных данных Windows и уходит только на адрес воркера. В режиме «Локально» воркер не используется. Бесплатный Colab обрывает сессию при простое — тогда задачи сами посчитаются на компьютере (если это возможно).":
      "The token is kept in Windows Credential Manager and is sent only to the worker address. In “Local” mode the worker is not used. Free Colab drops idle sessions — then jobs fall back to this computer (when possible).",
    "Очередь задач: экспорт, 3D, озвучка — пауза, отмена, нагрузка CPU/памяти": "Job queue: export, 3D, voice-over — pause, cancel, CPU/memory load",
    "⏳ Задачи": "⏳ Jobs",
    "Очередь задач": "Job queue",
    "Готовые результаты ретуши, 3D и озвучки. Те же входы и настройки — ответ мгновенно, без пересчёта.":
      "Finished retouch, 3D and voice results. Same inputs and settings — instant answer, no recompute.",
    "Кэш: …": "Cache: …",
    "Считать заново, даже если такой результат уже есть": "Recompute even if this result already exists",
    "пересчитывать": "recompute",
    "Очистить кэш": "Clear cache",
    "Тяжёлые задачи (экспорт, 3D) идут по одной — остальные ждут очереди, чтобы ноутбук не захлебнулся.":
      "Heavy jobs (export, 3D) run one at a time — the rest wait in line so the laptop does not choke.",
    "Раскадровка: сцены карточками → на таймлайн": "Storyboard: scenes as cards → to the timeline",
    "🎬 Раскадровка": "🎬 Storyboard",
    "Горячие клавиши (?)": "Keyboard shortcuts (?)",
    "⌨ Клавиши": "⌨ Shortcuts",
    "Собрать MP4 (Ctrl+M)": "Build MP4 (Ctrl+M)",
    "⬇ Экспорт": "⬇ Export",
    // left tabs
    "Твои файлы": "Your files",
    "Медиа": "Media",
    "Надписи и субтитры": "Titles and subtitles",
    "Текст": "Text",
    "Переходы между клипами": "Transitions between clips",
    "Переходы": "Transitions",
    "Цвет и движение камеры": "Color and camera motion",
    "Эффекты": "Effects",
    "Озвучка текста голосом": "Text-to-speech voice-over",
    "Озвучка": "Voice",
    "Создать картинку по описанию": "Create an image from a description",
    "ИИ-картинка": "AI image",
    "3D-модель в видеоклип": "3D model to video clip",
    "Покадровая анимация": "Stop-motion animation",
    "Покадрово": "Stop motion",
    "Громкость дорожек и авто-приглушение музыки под голос": "Track volume and auto-ducking music under voice",
    "Микшер": "Mixer",
    "Убрать объект, дорисовать края, увеличить, плавность кадров": "Remove objects, extend edges, upscale, smooth motion",
    "Ретушь": "Retouch",
    "Готовые цепочки в один клик": "One-click chains",
    "Рецепты": "Recipes",
    // recipes
    "Рецепт — несколько шагов подряд одной кнопкой. Выдели картинки в медиатеке (Ctrl+клик — несколько), выбери рецепт, при желании впиши текст. Результат ляжет на таймлайн с курсора. Если шаг сделать нельзя (например, нет GPU-воркера), рецепт честно откажет до начала работы.":
      "A recipe runs several steps with one button. Select images in the media bin (Ctrl+click for several), pick a recipe, optionally type text. The result lands on the timeline at the playhead. If a step cannot run (e.g. no GPU worker), the recipe refuses before starting.",
    "Картинки не выделены": "No images selected",
    "Текст для озвучки и субтитров (для 9:16 — по строке на сцену)": "Text for voice-over and subtitles (for 9:16 — one line per scene)",
    "Голос": "Voice",
    "Где считать": "Run on",
    "Авто": "Auto",
    "Этот компьютер": "This computer",
    "GPU-воркер": "GPU worker",
    "▶ Запустить рецепт": "▶ Run recipe",
    "Фото → 3D-облёт с озвучкой": "Photo → 3D orbit with voice-over",
    "Картинка → 3D-модель на GPU-воркере (TRELLIS или TripoSR) → облёт камерой в Blender → голос Silero и субтитр.":
      "Image → 3D model on the GPU worker (TRELLIS or TripoSR) → Blender camera orbit → Silero voice and subtitle.",
    "Объект без фона поверх фона": "Cut-out object over a background",
    "Первая выделенная картинка — объект (фон вырежется), вторая — новый фон. Объект ложится сверху с лёгким наездом.":
      "The first selected image is the object (its background is removed), the second is the new background. The object goes on top with a gentle push-in.",
    "Вертикальный ролик 9:16 с субтитрами": "Vertical 9:16 video with subtitles",
    "Картинки дорисовываются до 9:16, каждая строка текста — субтитр и реплика своей сцены. Откроется раскадровка: проверь и нажми «→ На таймлайн».":
      "Images are extended to 9:16, each text line becomes the subtitle and line of its scene. The storyboard opens: review it and press “→ To timeline”.",
    "Запускаю…": "Starting…",
    "Фото на широкий кадр с подписью": "Photo to widescreen with a caption",
    "Дорисовать края картинки до 16:9 без обрезки (OpenCV, офлайн) → таймлайн с подписью на 4 с.":
      "Extend the image to 16:9 without cropping (OpenCV, offline) → timeline with a 4 s caption.",
    "Картинка → 3D-модель на GPU-воркере → облёт камерой в Blender → голос Silero → таймлайн с субтитром.":
      "Image → 3D model on the GPU worker → Blender camera orbit → Silero voice → timeline with a subtitle.",
    "Граф выполнен": "Graph finished",
    "Картинка по тексту → кадр": "Text to picture → shot",
    "Текст → картинка 16:9 (FLUX.1-schnell или SDXL-Turbo на GPU-воркере, либо бесплатный Hugging Face Space FLUX.1-schnell) → таймлайн на 4 с.":
      "Text → 16:9 picture (FLUX.1-schnell or SDXL-Turbo on the GPU worker, or the free Hugging Face Space FLUX.1-schnell) → timeline for 4 s.",
    // text to picture
    "Картинка по тексту": "Text to picture",
    "Например: cinematic crystal city at dawn, volumetric light, 35mm": "For example: cinematic crystal city at dawn, volumetric light, 35mm",
    "Вариант": "Variant",
    "Где рисовать": "Where to draw",
    "Авто: GPU-воркер, если готов, иначе Hugging Face Space": "Auto: GPU worker if ready, otherwise Hugging Face Space",
    "Только GPU-воркер (FLUX.1-schnell с HF_TOKEN, иначе SDXL-Turbo)": "GPU worker only (FLUX.1-schnell with HF_TOKEN, otherwise SDXL-Turbo)",
    "Только Hugging Face Space (FLUX.1-schnell)": "Hugging Face Space only (FLUX.1-schnell)",
    "Новая картинка в медиатеку. Тот же текст и вариант — тот же результат из кэша":
      "A new picture in the media bin. Same text and variant — same result from cache",
    "🎨 Нарисовать картинку ☁": "🎨 Draw picture ☁",
    "Hugging Face Space — бесплатная общая очередь без аккаунта: бывает очередь, а дневная бесплатная квота GPU может закончиться — тогда честный отказ. В режиме «Локально» картинка по тексту не рисуется.":
      "Hugging Face Space is a free shared queue without an account: there may be a wait, and the daily free GPU quota can run out — then you get an honest refusal. In “Local” mode text-to-picture does not run.",
    "Рисую…": "Drawing…",
    "Опиши картинку хотя бы парой слов": "Describe the picture in at least a couple of words",
    "Проверяю GPU-воркер (до 3 с)…": "Checking the GPU worker (up to 3 s)…",
    // retouch
    "Выдели файл в медиатеке (или клип на таймлайне). Результат — новый файл в медиатеке; можно сразу положить его версией в выбранный клип. Кнопки без ☁ всегда считаются на этом компьютере, без интернета.":
      "Select a file in the media bin (or a clip on the timeline). The result is a new media file; it can go straight into the selected clip as a version. Buttons without ☁ always run on this computer, offline.",
    "Файл не выбран": "No file selected",
    "добавить результат версией в выбранный клип": "add the result as a version of the selected clip",
    "Где считать ☁-задачи": "Where ☁ jobs run",
    "Авто: GPU-воркер, если готов, иначе этот компьютер": "Auto: GPU worker if ready, otherwise this computer",
    "Только этот компьютер": "This computer only",
    "Только GPU-воркер": "GPU worker only",
    "Картинка": "Image",
    "Вырезать объект: PNG с прозрачным фоном (rembg — на компьютере или на GPU-воркере)": "Cut out the subject: PNG with transparent background (rembg — local or GPU worker)",
    "✂ Убрать фон ☁": "✂ Remove background ☁",
    "Закрась объект кистью — OpenCV заполнит место фоном": "Paint over the object — OpenCV fills it with background",
    "🧽 Убрать объект (кисть)": "🧽 Remove object (brush)",
    "Расширить картинку до формата без обрезки": "Extend the image to the format without cropping",
    "↔ Дорисовать края до": "↔ Extend edges to",
    "Depth Anything V2: карта глубины на этом компьютере → ролик 16:9 с объёмным сдвигом планов (ffmpeg). Модель ~95 МБ скачивается один раз":
      "Depth Anything V2: a depth map on this computer → a 16:9 clip with layered parallax motion (ffmpeg). The ~95 MB model downloads once",
    "🌊 Параллакс по глубине": "🌊 Depth parallax",
    "Строю параллакс по глубине": "Building depth parallax",
    "Real-ESRGAN ×2: на GPU-воркере или на компьютере (ncnn), иначе Lanczos": "Real-ESRGAN ×2: GPU worker or local (ncnn), otherwise Lanczos",
    "🔍 Увеличить чётче ×2 ☁": "🔍 Upscale ×2 ☁",
    "Только на GPU-воркере ☁": "GPU worker only ☁",
    "TRELLIS, если установлен на воркере, иначе TripoSR: 3D-модель .glb из одной картинки (лучше объект на простом фоне). Появится в медиатеке, оттуда — во вкладку 3D":
      "TRELLIS when installed on the worker, otherwise TripoSR: a .glb 3D model from one image (best: object on a plain background). Appears in the media bin, then use the 3D tab",
    "🧊 Фото → 3D-модель ☁": "🧊 Photo → 3D model ☁",
    "Движение камеры (необязательно): slow push in, orbit left…": "Camera motion (optional): slow push in, orbit left…",
    "LTX-Video: ролик ~2 с (49 кадров, 24 к/с) из картинки по описанию движения. Проверено: 25 кадров на RTX 4090 — 33 с":
      "LTX-Video: a ~2 s clip (49 frames, 24 fps) from an image, guided by the motion text. Measured: 25 frames on an RTX 4090 took 33 s",
    "🎬 Оживить фото (ИИ-видео) ☁": "🎬 Animate photo (AI video) ☁",
    "Видео": "Video",
    "Дорисовать промежуточные кадры (ffmpeg minterpolate)": "Interpolate in-between frames (ffmpeg minterpolate)",
    "🎞 Плавность": "🎞 Smooth motion",
    "60 кадров/с": "60 fps",
    "замедлить ×2": "slow down ×2",
    "замедлить ×4": "slow down ×4",
    "Честно о качестве: «Убрать объект» хорошо стирает мелочь — провода, надписи, пятна, мелкие предметы; большой объект смажется. «Края» продолжают картинку зеркально с размытием — для фона под титры, не для новых деталей. Настоящая ИИ-дорисовка — во вкладке 06 (ComfyUI или платно с подтверждением цены).":
      "Honest note on quality: “Remove object” erases small things well — wires, text, spots, small items; a large object will smear. “Edges” mirror and blur the picture — good as a title background, not for new detail. Real AI outpainting lives in tab 06 (ComfyUI, or paid after a price confirmation).",
    "Дорисовываю края": "Extending edges",
    "Увеличиваю": "Upscaling",
    "Убираю фон": "Removing background",
    "Строю 3D-модель": "Building 3D model",
    "Оживляю фото": "Animating photo",
    "Считаю плавность": "Interpolating frames",
    "Убираю объект": "Removing object",
    "в медиатеке": "in the media bin",
    "Файл не выбран — кликни картинку или видео в медиатеке": "No file selected — click an image or video in the media bin",
    "· взято из кэша, без пересчёта": "· taken from cache, no recompute",
    "· 3D-модель в медиатеке: открой вкладку «3D», чтобы снять облёт": "· 3D model is in the media bin: open the “3D” tab to render an orbit",
    // mixer
    "Громкость каждой дорожки целиком. «Голос» — дорожка, под которую приглушается музыка. «Приглушать» — эта дорожка станет тише, пока звучит голос.":
      "Volume of each whole track. “Voice” is the track that music ducks under. “Duck” makes this track quieter while the voice plays.",
    "Насколько приглушать": "Ducking amount",
    "слегка": "light",
    "заметно": "medium",
    "сильно": "strong",
    "В экспорте приглушение делает компрессор по голосу (sidechaincompress), плавно: атака 20 мс, отпускание 0,4 с. В просмотре — упрощённо, по наличию голосового клипа.":
      "On export, ducking is done by a voice-keyed compressor (sidechaincompress), smoothly: 20 ms attack, 0.4 s release. The preview is simplified — based on whether a voice clip is present.",
    "Нет звуковых дорожек.": "No audio tracks.",
    "звук из видео": "audio from video",
    "звук": "audio",
    "Без звука": "Muted",
    "Приглушать": "Duck",
    // media
    "+ Импорт файлов": "+ Import files",
    "Или перетащи файлы сюда из папки. Картинки, видео, звук, 3D (.glb/.vrm). Потом тащи карточку вниз на дорожку, или дважды кликни, и она встанет на курсор.":
      "Or drag files here from a folder. Images, video, audio, 3D (.glb/.vrm). Then drag a card down onto a track, or double-click to drop it at the playhead.",
    "Все": "All",
    "Картинки": "Images",
    "Звук": "Audio",
    "Тег": "Tag",
    "Показать только файлы с этим тегом": "Show only files with this tag",
    "все": "all",
    "поиск по имени": "search by name",
    "Фильтр по имени файла": "Filter by file name",
    "теги через запятую: город, ночь, дубль": "comma-separated tags: city, night, take",
    "Теги выбранных файлов": "Tags of selected files",
    "Записать теги выбранным файлам": "Write tags to selected files",
    "🏷 Сохранить": "🏷 Save",
    "Поставить на курсор": "Place at playhead",
    "Убрать из медиатеки": "Remove from media bin",
    "В этом фильтре пусто.": "Nothing in this filter.",
    "Медиатека пустая. Нажми «+ Импорт файлов» или перетащи файлы сюда.": "The media bin is empty. Press “+ Import files” or drag files here.",
    "обрыв связи с сервером": "connection to the server lost",
    // text / transitions / effects
    "Клик ставит надпись на курсор (дорожка «Текст»). Текст, размер, цвет и место меняются справа в «Свойствах».":
      "Click to place a title at the playhead (track “Text”). Text, size, color and position are edited on the right in “Properties”.",
    "Перетащи переход на клип (он сработает в начале клипа) или выдели клипы и кликни.": "Drag a transition onto a clip (it plays at the clip start) or select clips and click.",
    "Длительность, с": "Duration, s",
    "Поставить на все стыки дорожки": "Apply to every cut on the track",
    "Выдели клип(ы) на таймлайне и кликни эффект. Тонкая настройка справа.": "Select clip(s) on the timeline and click an effect. Fine-tune on the right.",
    "Цвет": "Color",
    "Движение и появление": "Motion and fades",
    "Без перехода": "No transition",
    "Резкая склейка": "Hard cut",
    "Наплыв": "Dissolve",
    "Плавное растворение": "Smooth cross-fade",
    "Через чёрное": "Dip to black",
    "Затемнение и появление": "Fade out and in",
    "Сдвиг влево": "Slide left",
    "Новый кадр въезжает справа": "New shot slides in from the right",
    "Сдвиг вправо": "Slide right",
    "Въезжает слева": "Slides in from the left",
    "Сдвиг вверх": "Slide up",
    "Въезжает снизу": "Slides in from the bottom",
    "Сдвиг вниз": "Slide down",
    "Въезжает сверху": "Slides in from the top",
    "Заголовок": "Title",
    "крупно, по центру": "large, centered",
    "Подзаголовок": "Subtitle line",
    "под заголовком": "below the title",
    "Субтитр": "Subtitle",
    "внизу на плашке": "bottom, on a box",
    "Титр в углу": "Corner caption",
    "сверху справа": "top right",
    "Большой центр": "Big center",
    "одно слово": "one word",
    "Нижняя плашка": "Lower third",
    "имя / подпись": "name / caption",
    "Обычный": "Normal",
    "Ч/Б": "B/W",
    "Ярче": "Brighter",
    "Кино": "Cinema",
    "Выцветший": "Faded",
    "Сочный": "Vivid",
    "Темнее": "Darker",
    "Контраст": "Contrast",
    "Наезд": "Push in",
    "камера приближается": "camera moves closer",
    "Отъезд": "Pull out",
    "камера отдаляется": "camera moves away",
    "Без движения": "No motion",
    "убрать наезд": "remove push-in",
    "Появление": "Fade in",
    "из прозрачного": "from transparent",
    "Исчезновение": "Fade out",
    "в прозрачное": "to transparent",
    "Картинка в картинке": "Picture in picture",
    "маленькое окно": "small window",
    "На весь кадр": "Fill frame",
    "без чёрных полос": "no black bars",
    "Сбросить положение": "Reset position",
    "как было": "as it was",
    "переходы работают на видеодорожках": "transitions work on video tracks",
    "На дорожке нет стыков: клипы должны стоять вплотную друг к другу.": "No cuts on this track: clips must touch each other.",
    "цвет меняется у видео и картинок": "color applies to video and images",
    "эффект для видео и картинок": "effect for video and images",
    // voice / AI image
    "Пишешь текст, локальный голос Silero его читает. Звук встаёт на дорожку «Голос» с курсора. Интернет не нужен.":
      "Type text and the local Silero voice reads it. The audio goes onto the “Voice” track at the playhead. No internet needed.",
    "Например: Привет! Это наш город…": "For example: Hi! This is our city…",
    "+ субтитр": "+ subtitle",
    "Озвучить и поставить": "Voice and place",
    "Напиши текст для озвучки.": "Type text to voice.",
    "Синтезирую голос…": "Synthesizing voice…",
    "Опиши картинку по-русски. Готовая картинка попадёт в медиатеку и сразу на курсор.": "Describe the image. The result goes into the media bin and straight to the playhead.",
    "Например: девушка кормит уток у пруда, утро, кино": "For example: a girl feeding ducks by a pond, morning, cinematic",
    "Режим:": "Mode:",
    "— генерация с нуля идёт бесплатно (ComfyUI локально или Pollinations в сети).": "— generation from scratch is free (local ComfyUI or Pollinations online).",
    "сразу на таймлайн": "straight to the timeline",
    "Создать картинку": "Create image",
    "Опиши картинку хотя бы парой слов.": "Describe the image in at least a couple of words.",
    "Создаю картинку… обычно 10–60 секунд.": "Creating the image… usually 10–60 seconds.",
    "генератор не вернул файл": "the generator returned no file",
    // 3D
    "3D-модель рендерится в Blender в видеоклип: оборот, покачивание или статика. С прозрачным фоном её можно ставить поверх другого видео (дорожка «Видео 2»).":
      "The 3D model is rendered in Blender into a video clip: full turn, sway or static. With a transparent background it can go over other video (track “Video 2”).",
    "Каталог моделей": "Model catalog",
    "Модель": "Model",
    "Живое 3D-окно в плеере: крути мышкой, свет и камера как в будущем рендере": "Live 3D view in the player: orbit with the mouse, light and camera match the render",
    "🧊 Открыть 3D-сцену в плеере": "🧊 Open 3D scene in the player",
    "Сцена: свет, фон, камера": "Scene: light, background, camera",
    "Свет: откуда, °": "Light: direction, °",
    "Свет: высота, °": "Light: elevation, °",
    "Яркость света": "Light intensity",
    "Цвет света": "Light color",
    "Фон": "Background",
    "Пол": "Floor",
    "Камера: старт, °": "Camera: start, °",
    "Камера: финиш, °": "Camera: end, °",
    "Дистанция": "Distance",
    "Высота камеры": "Camera height",
    "Наезд к концу": "Push-in at the end",
    "Проиграть путь камеры и движение модели в 3D-окне": "Play the camera path and model motion in the 3D view",
    "▶ Проиграть путь": "▶ Play path",
    "❚❚ Стоп": "❚❚ Stop",
    "Взять ракурс, который ты выставил мышкой в 3D-окне, как старт камеры": "Use the angle you set with the mouse in the 3D view as the camera start",
    "📷 Ракурс из окна → старт": "📷 View angle → start",
    "Сброс": "Reset",
    "Камера облетает модель от «старта» до «финиша» (в градусах вокруг неё) за длину клипа. Наезд меньше 1 — камера приближается, больше 1 — отъезжает. Blender рендерит ровно эту сцену.":
      "The camera orbits the model from “start” to “end” (degrees around it) over the clip length. Push-in below 1 moves closer, above 1 moves away. Blender renders exactly this scene.",
    "Движение": "Motion",
    "оборот 360°": "full turn 360°",
    "покачивание": "sway",
    "статично": "static",
    "Секунд": "Seconds",
    "Поворот°": "Yaw°",
    "прозрачный фон (поверх видео)": "transparent background (over video)",
    "Сделать клип из 3D": "Make a clip from 3D",
    "Скелет и анимация (Mixamo/VRoid/Tripo) делаются во вкладке": "Rigging and animation (Mixamo/VRoid/Tripo) are done in tab",
    ", готовые модели появятся здесь в списке.": ", finished models show up in this list.",
    "Выбери модель.": "Pick a model.",
    "Blender рендерит… обычно 1–5 минут.": "Blender is rendering… usually 1–5 minutes.",
    "Загружаю модель…": "Loading model…",
    "Сначала выбери модель.": "Pick a model first.",
    "Загружаю Three.js…": "Loading Three.js…",
    "Открой 3D-сцену и выставь ракурс мышкой.": "Open the 3D scene and set the angle with the mouse.",
    "Моделей нет: импортируй .glb/.vrm в медиатеку или сделай в 05 · 3D Studio.": "No models: import a .glb/.vrm into the media bin or make one in 05 · 3D Studio.",
    "моделей нет: импортируй .glb в медиатеку": "no models: import a .glb into the media bin",
    "3D-сцена": "3D scene",
    "✕ Закрыть 3D": "✕ Close 3D",
    // stop motion
    "Покадровая анимация, как в Stop Motion Studio. Загружаешь кадры по порядку (женщина стоит, шаг, достала телефон… кормит уток), и они встают подряд на «Видео 1». В плеере есть «луковая кожура», то есть полупрозрачный предыдущий кадр.":
      "Stop-motion like Stop Motion Studio. Load frames in order (a woman stands, steps, takes out her phone… feeds ducks) and they line up on “Video 1”. The player has onion skin — the previous frame shown semi-transparent.",
    "Кадров в секунду": "Frames per second",
    "Держать кадр": "Hold each frame",
    "1 (каждый кадр)": "1 (every frame)",
    "2 («на двойках»)": "2 (“on twos”)",
    "Загрузить кадры и разложить": "Load frames and lay them out",
    "Разложить выделенные картинки из медиатеки": "Lay out the selected images from the media bin",
    "Новый темп для выделенных клипов": "New timing for the selected clips",
    "В медиатеке выдели картинки (Ctrl+клик по карточкам), потом нажми снова.": "Select images in the media bin (Ctrl+click cards), then press again.",
    "Выдели клипы кадров на таймлайне.": "Select the frame clips on the timeline.",
    // brush, 3D view, compare
    "Закрась объект кистью": "Paint over the object",
    "Кисть": "Brush",
    "Очистить": "Clear",
    "Убрать": "Remove",
    "Тяни шторку": "Drag the wipe",
    "Как сравнивать": "Compare mode",
    "Шторка": "Wipe",
    "Рядом 50/50": "Side by side 50/50",
    "С какой версией сравнить": "Compare with version",
    "✕ Закрыть сравнение": "✕ Close compare",
    // transport
    "В начало (Home)": "To start (Home)",
    "Кадр назад (←)": "Frame back (←)",
    "Пуск/пауза (Пробел)": "Play/pause (Space)",
    "Кадр вперёд (→)": "Frame forward (→)",
    "В конец (End)": "To end (End)",
    "Повторять по кругу (отрезок I–O, если задан)": "Loop (the I–O range, if set)",
    "Повтор": "Loop",
    "Показывать предыдущий кадр полупрозрачно": "Show the previous frame semi-transparent",
    "Луковая кожура": "Onion skin",
    "Во весь экран": "Full screen",
    "Свойства": "Properties",
    // timeline toolbar
    "Выбор и перемещение (V)": "Select and move (V)",
    "↖ Выбор": "↖ Select",
    "Лезвие: клик по клипу режет его (B)": "Blade: click a clip to cut it (B)",
    "✂ Лезвие": "✂ Blade",
    "Разрезать по курсору (Ctrl+K)": "Split at playhead (Ctrl+K)",
    "Разрезать": "Split",
    "Дублировать (Ctrl+D)": "Duplicate (Ctrl+D)",
    "Дублировать": "Duplicate",
    "Удалить (Delete)": "Delete (Delete)",
    "Удалить": "Delete",
    "Удалить и сдвинуть остальное (Shift+Delete)": "Ripple delete (Shift+Delete)",
    "Удалить со сдвигом": "Ripple delete",
    "Отделить звук от видео на дорожку звука": "Detach audio from video onto an audio track",
    "Отделить звук": "Detach audio",
    "Привязка к краям клипов и курсору (S)": "Snap to clip edges and playhead (S)",
    "🧲 Привязка": "🧲 Snap",
    "Маркер на курсоре (M)": "Marker at playhead (M)",
    "⚑ Маркер": "⚑ Marker",
    "Начало отрезка (I)": "Range in (I)",
    "Конец отрезка (O)": "Range out (O)",
    "Новая видеодорожка": "New video track",
    "+ Видео": "+ Video",
    "Новая звуковая дорожка": "New audio track",
    "+ Звук": "+ Audio",
    "Новая текстовая дорожка": "New text track",
    "+ Текст": "+ Text",
    "Весь ролик в экран (Shift+Z)": "Fit the whole video (Shift+Z)",
    "↔ Весь": "↔ Fit",
    "Масштаб таймлайна (+ / -)": "Timeline zoom (+ / -)",
    "Масштаб": "Zoom",
    "Пусто. Импортируй файлы слева и перетащи их вниз на дорожки.": "Empty. Import files on the left and drag them down onto the tracks.",
    "видео": "video",
    "текст": "text",
    "Показать дорожку": "Show track",
    "Скрыть дорожку": "Hide track",
    "Включить звук": "Unmute",
    "Выключить звук": "Mute",
    "Двойной клик — переименовать": "Double-click to rename",
    "Удалить пустую дорожку": "Delete empty track",
    "Музыка": "Music",
    "Маркер": "Marker",
    "На дорожке есть клипы — сначала удали или перенеси их.": "The track has clips — delete or move them first.",
    "Это последняя дорожка такого типа.": "This is the last track of this kind.",
    "Название дорожки": "Track name",
    "Брось переход прямо на видеоклип.": "Drop the transition right onto a video clip.",
    "Выдели видеоклип со звуком.": "Select a video clip with audio.",
    // context menu
    "Разрезать здесь": "Split here",
    "Копировать": "Copy",
    "Вставить на курсор": "Paste at playhead",
    "Включить клип": "Enable clip",
    "Выключить клип": "Disable clip",
    "Вставить сюда": "Paste here",
    "Маркер сюда": "Marker here",
    "Удалить можно только пустую и не последнюю дорожку своего типа.": "Only an empty track that is not the last of its kind can be deleted.",
    // inspector
    "Свойства проекта": "Project properties",
    "Цвет фона": "Background color",
    "Как работать": "How it works",
    "Сразу для всех": "Apply to all",
    "Клип": "Clip",
    "Начало, с": "Start, s",
    "Длина, с": "Length, s",
    "С какой секунды исходника": "Source start, s",
    "Скорость, %": "Speed, %",
    "Задом наперёд": "Reverse",
    "Выключен": "Disabled",
    "Версии сцены (дубли)": "Scene versions (takes)",
    "Надпись": "Caption",
    "Размер": "Size",
    "Жирный": "Bold",
    "Плашка": "Box",
    "Цвет плашки": "Box color",
    "По горизонтали, %": "Horizontal, %",
    "По вертикали, %": "Vertical, %",
    "Прозрачность, %": "Opacity, %",
    "Положение и размер": "Position and size",
    "Вписать": "Fit",
    "целиком (с полосами)": "whole (with bars)",
    "на весь кадр (обрезать)": "fill frame (crop)",
    "Масштаб, %": "Scale, %",
    "Сдвиг X, %": "Offset X, %",
    "Сдвиг Y, %": "Offset Y, %",
    "Поворот, °": "Rotation, °",
    "Отразить ↔": "Flip ↔",
    "Отразить ↕": "Flip ↕",
    "Обрезка краёв": "Crop edges",
    "Слева, %": "Left, %",
    "Справа, %": "Right, %",
    "Сверху, %": "Top, %",
    "Снизу, %": "Bottom, %",
    "Движение камеры (наезд)": "Camera motion (push-in)",
    "Зум в начале, %": "Zoom at start, %",
    "Зум в конце, %": "Zoom at end, %",
    "Яркость": "Brightness",
    "Контраст, %": "Contrast, %",
    "Насыщенность, %": "Saturation, %",
    "LUT (цветовой стиль)": "LUT (color style)",
    "Стиль": "Style",
    "без LUT": "no LUT",
    "Сила, %": "Strength, %",
    "ffmpeg применит настоящий .cube к кадру под курсором": "ffmpeg applies the real .cube to the frame at the playhead",
    "Точный кадр: до / после": "Exact frame: before / after",
    "LUT — файл .cube из assets/luts (свои тоже можно положить туда). В просмотре цвет примерный, в экспорте — точный. Кнопка «Точный кадр» показывает реальный результат шторкой.":
      "A LUT is a .cube file from assets/luts (you can add your own). Preview color is approximate, export is exact. “Exact frame” shows the real result with a wipe.",
    "Переход в начале клипа": "Transition at clip start",
    "Тип": "Type",
    "Наплыв и сдвиг работают, когда клип стоит вплотную к предыдущему на этой же дорожке.": "Dissolve and slide work when the clip touches the previous one on the same track.",
    "Появление / исчезновение": "Fade in / out",
    "Появление, с": "Fade in, s",
    "Исчезновение, с": "Fade out, s",
    "Громкость, %": "Volume, %",
    "Выше 100% усиливает при экспорте (в просмотре слышно максимум 100%).": "Above 100% boosts on export (preview plays at most 100%).",
    "Удалить клип": "Delete clip",
    "ffmpeg считает кадр…": "ffmpeg is rendering the frame…",
    "в монтаже": "in the edit",
    "Поставить эту версию в монтаж": "Use this version in the edit",
    "Взять": "Use",
    "Убрать из версий (файл останется в медиатеке)": "Remove from versions (the file stays in the media bin)",
    "Выдели файл(ы) в медиатеке слева, потом нажми": "Select file(s) in the media bin on the left, then press",
    "Сравнить версии в окне просмотра": "Compare versions in the viewer",
    "Чтобы добавить версию, выдели файл в медиатеке.": "To add a version, select a file in the media bin.",
    "звук сравнивается на слух: переключай «Взять»": "audio is compared by ear: toggle “Use”",
    // export
    "Экспорт видео": "Export video",
    "Высокое (медленнее)": "High (slower)",
    "Черновик (быстро)": "Draft (fast)",
    "Мастер: −16 LUFS + проверка качества": "Master: −16 LUFS + quality check",
    "Выравниваю громкость до -16 LUFS…": "Normalizing loudness to -16 LUFS…",
    "Проверка качества (Media QA)…": "Quality check (Media QA)…",
    "Готовлю граф ffmpeg…": "Preparing the ffmpeg graph…",
    "Ставлю печать ProofPack…": "Recording the ProofPack seal…",
    "Что собрать": "Range",
    "Весь ролик": "Whole video",
    "Только отрезок I–O": "I–O range only",
    "Кодировать видео встроенной графикой Intel: процессор свободнее, ноутбук меньше греется. Если не получится — соберу обычным способом":
      "Encode with Intel integrated graphics: frees the CPU, the laptop runs cooler. Falls back to the normal encoder if it fails",
    "Записать SHA-256 отпечаток готового MP4 (DUP ProofPack). Потом можно проверить, что файл не меняли. Это не «подлинник» и не проверка качества":
      "Record a SHA-256 fingerprint of the finished MP4 (DUP ProofPack). Later you can check the file was not changed. It is not an authenticity or quality check",
    "Печать ProofPack": "ProofPack seal",
    "Открыть / скачать MP4": "Open / download MP4",
    "Сверить текущий MP4 с его печатью ProofPack": "Check the current MP4 against its ProofPack seal",
    "Проверить печать": "Verify seal",
    "Собрать MP4": "Build MP4",
    "(есть на этом компьютере)": "(available on this computer)",
    "(нет на этом компьютере)": "(not available on this computer)",
    "Эта версия файла уже запечатана": "This version of the file is already sealed",
    "Печать поставлена": "Seal recorded",
    "Таймлайн пустой.": "The timeline is empty.",
    "x264 (процессор)": "x264 (CPU)",
    "Печать ProofPack = SHA-256 отпечаток этого MP4 на момент сборки. Совпадение при проверке значит только, что файл побайтно тот же. Это не «подлинник», не авторство, не проверка качества и не PASS.":
      "ProofPack seal = SHA-256 fingerprint of this MP4 at build time. A match on check only means the file is byte-identical. It is not authenticity, authorship, a quality check or a PASS.",
    "QuickSync недоступен на этом компьютере — собрал обычным кодировщиком (x264)": "QuickSync is not available on this computer — built with the normal encoder (x264)",
    // storyboard
    "Раскадровка": "Storyboard",
    "Карточки = сцены по порядку. Перетаскивай карточки, чтобы поменять порядок; перетащи файл из медиатеки на карточку, чтобы дать ей кадр.":
      "Cards = scenes in order. Drag cards to reorder; drop a media file on a card to give it a shot.",
    "✕ Закрыть": "✕ Close",
    "+ Карточка": "+ Card",
    "Каждый выделенный в медиатеке файл станет карточкой": "Every file selected in the media bin becomes a card",
    "+ Из выделенных файлов": "+ From selected files",
    "Собрать карточки из клипов на «Видео 1»": "Build cards from the clips on “Video 1”",
    "⟲ Из таймлайна": "⟲ From timeline",
    "Куда": "Where",
    "в конец ролика": "at the end of the video",
    "с курсора": "at the playhead",
    "заменить «Видео 1» целиком": "replace “Video 1” entirely",
    "текст карточки — субтитром": "card text as a subtitle",
    "озвучить реплики (Silero, локально)": "voice the lines (Silero, local)",
    "→ На таймлайн": "→ To timeline",
    "Раньше": "Earlier",
    "Позже": "Later",
    "Поставить кадр из выделенного в медиатеке": "Use the shot selected in the media bin",
    "Удалить карточку": "Delete card",
    "Сцена (заголовок)": "Scene (title)",
    "Текст на экране (субтитр)": "On-screen text (subtitle)",
    "Реплика для озвучки": "Line to voice",
    "Переход в начале сцены": "Transition at scene start",
    "Пусто. Нажми «+ Карточка» или выдели файлы в медиатеке и «+ Из выделенных файлов».": "Empty. Press “+ Card” or select files in the media bin and “+ From selected files”.",
    "перетащи сюда файл": "drop a file here",
    "или «кадр из выделенного»": "or “shot from selection”",
    "Выдели картинки или видео в медиатеке (Ctrl+клик — несколько).": "Select images or videos in the media bin (Ctrl+click for several).",
    "Сначала выдели картинку или видео в медиатеке.": "Select an image or video in the media bin first.",
    "Раскадровка пустая.": "The storyboard is empty.",
    // shortcuts
    "Горячие клавиши (как в Premiere / DaVinci)": "Keyboard shortcuts (as in Premiere / DaVinci)",
    "Пробел": "Space",
    "Пуск / пауза": "Play / pause",
    "Назад / стоп / вперёд (L ещё раз — быстрее)": "Back / stop / forward (L again — faster)",
    "Кадр назад / вперёд": "Frame back / forward",
    "5 кадров": "5 frames",
    "Предыдущий / следующий стык клипов": "Previous / next clip cut",
    "В начало / в конец": "To start / to end",
    "Начало / конец отрезка (для повтора и экспорта)": "Range in / out (for loop and export)",
    "Сбросить отрезок I–O": "Clear the I–O range",
    "Маркер на курсоре": "Marker at playhead",
    "Инструмент «Выбор»": "Select tool",
    "Инструмент «Лезвие»": "Blade tool",
    "Разрезать по курсору": "Split at playhead",
    "Разрезать все дорожки": "Split all tracks",
    "Удалить (оставить пустое место)": "Delete (leave a gap)",
    "Удалить и сдвинуть остальное": "Ripple delete",
    "Обрезать начало / конец клипа до курсора со сдвигом": "Ripple trim clip start / end to the playhead",
    "Копировать / вставить на курсор": "Copy / paste at playhead",
    "Сдвинуть клип на кадр": "Nudge clip by a frame",
    "Выключить / включить клип": "Disable / enable clip",
    "Выделить все клипы": "Select all clips",
    "Снять выделение": "Deselect",
    "Привязка вкл/выкл": "Snap on/off",
    "Масштаб таймлайна": "Timeline zoom",
    "Весь ролик в экран": "Fit the whole video",
    "Отменить / повторить": "Undo / redo",
    "Импорт файлов": "Import files",
    "Экспорт MP4": "Export MP4",
    "Сохранить сейчас": "Save now",
    "Эта подсказка": "This help",
    // queue, worker, save state
    "ошибка запуска": "start failed",
    "ошибка": "error",
    "отменено в очереди задач": "cancelled in the job queue",
    "в очереди": "queued",
    "идёт": "running",
    "пауза": "paused",
    "готово": "done",
    "отменено": "cancelled",
    "нет данных": "no data",
    "Задач пока нет. Экспорт, 3D-клипы и озвучка появятся здесь.": "No jobs yet. Export, 3D clips and voice-over show up here.",
    "Заморозить процесс ffmpeg/Blender": "Freeze the ffmpeg/Blender process",
    "⏸ Пауза": "⏸ Pause",
    "▶ Дальше": "▶ Resume",
    "✕ Отмена": "✕ Cancel",
    "В очереди…": "Queued…",
    "Запуск…": "Starting…",
    "Готово": "Done",
    "Отменено": "Cancelled",
    "Ошибка": "Error",
    "Отменяю…": "Cancelling…",
    "Пауза": "Paused",
    "Продолжаю…": "Resuming…",
    "готов": "ready",
    "занят": "busy",
    "не готов": "not ready",
    "не отвечает": "not responding",
    "токен не подошёл": "token rejected",
    "интернет выключен": "internet is off",
    "режим «Локально»": "“Local” mode",
    "нет токена": "no token",
    "нет": "no",
    "нет rembg": "no rembg",
    "только с подтверждением цены": "only after a price confirmation",
    "закрыты": "closed",
    "Воркер отключён, токен удалён.": "Worker disconnected, token removed.",
    "Связь есть — тяжёлые задачи пойдут на GPU.": "Connected — heavy jobs will go to the GPU.",
    "Проверяю связь (до 3 с)…": "Checking the connection (up to 3 s)…",
    "Отключаю…": "Disconnecting…",
    "Проверяю…": "Checking…",
    "Удалить все готовые результаты из кэша? Файлы в проектах останутся.": "Delete all finished results from the cache? Files in projects stay.",
    "изменено…": "changed…",
    "изменено": "changed",
    "сохраняю…": "saving…",
    "сохранено ✓": "saved ✓",
    "открыт ✓": "opened ✓",
    "файла": "file",
    "Имя нового проекта латиницей (буквы, цифры, - и _), например: utki": "New project name in Latin letters (letters, digits, - and _), e.g. ducks",
    "Видео 1": "Video 1",
    "Видео 2": "Video 2",
    // power mode badge and the side-panel power box
    "Локально": "Local",
    "Бесплатно": "Free",
    "Платно 🔒": "Paid 🔒",
    "Платное заблокировано": "Paid is blocked",
    "Платное — только после окна с ценой": "Paid — only after the price window",
    "Офлайн · лёгкий режим": "Offline · light mode",
    "Интернет: ON": "Internet: ON",
    "Интернет: OFF (локально)": "Internet: OFF (local)",
    "Интернет: ON (онлайн)": "Internet: ON (online)",
    "Интернет: ON (нет сети → офлайн)": "Internet: ON (no network → offline)",
    "Локально на ноутбуке": "Local on the laptop",
    "Бесплатная сеть": "Free network",
    "Платно с подтверждением": "Paid with confirmation",
    "Всё на этом компьютере: монтаж, озвучка Silero, Blender, ComfyUI. Интернет выключен, тяжёлые задачи идут на половине ядер, чтобы ноутбук не грелся.":
      "Everything on this computer: editing, Silero voice, Blender, ComfyUI. Internet is off, heavy jobs use half the cores so the laptop stays cool.",
    "Можно бесплатные сервисы в сети (Pollinations, Hugging Face, стоки, облачный текстовый ИИ). Все платные API заблокированы.":
      "Free online services are allowed (Pollinations, Hugging Face, stock sites, cloud text AI). All paid APIs are blocked.",
    "Как «Бесплатная сеть», но платный сервис можно запустить: каждый раз появится окно с ценой, без твоего «Оплатить» ничего не спишется.":
      "Like “Free network”, but a paid service can run: a price window appears every time, nothing is charged without your “Pay”.",
    // project inspector
    "Длительность": "Duration",
    "1. Слева «+ Импорт файлов» (картинки, видео, звук, 3D).": "1. On the left, “+ Import files” (images, video, audio, 3D).",
    "2. Перетащи карточку вниз на дорожку.": "2. Drag a card down onto a track.",
    "3. Клик по клипу открывает его настройки здесь.": "3. Clicking a clip opens its settings here.",
    "4. Края клипа тянутся мышкой (обрезка), сам клип перетаскивается.": "4. Drag clip edges to trim, drag the clip to move it.",
    "5. Пробел запускает просмотр, «⬇ Экспорт» собирает MP4.": "5. Space plays the preview, “⬇ Export” builds the MP4.",
    "Правый клик по клипу — меню. Все клавиши: кнопка «⌨ Клавиши».": "Right-click a clip for the menu. All keys: the “⌨ Shortcuts” button.",
    "Заблокировать": "Lock",
    "Разблокировать": "Unlock",
    // multi-select inspector, versions
    "Длина каждого, с": "Length of each, s",
    "Задать длину и сдвинуть подряд": "Set length and pack back to back",
    "Переход": "Transition",
    "Поставить переход": "Apply transition",
    "Удалить выбранные": "Delete selected",
    "Цвет и движение для всех сразу — во вкладке «Эффекты» слева.": "Color and motion for all at once — in the “Effects” tab on the left.",
    "Положи в один клип несколько вариантов (v1, v2, v3…) и переключай одним кликом — место, длина и эффекты клипа сохраняются.":
      "Put several variants (v1, v2, v3…) into one clip and switch with one click — clip position, length and effects are kept.",
    "Положи в один клип несколько вариантов (v1, v2, v3…) и переключай одним кликом — место, длина и эффекты клипа сохраняются. Чтобы добавить версию, выдели файл в медиатеке.":
      "Put several variants (v1, v2, v3…) into one clip and switch with one click — clip position, length and effects are kept. To add a version, select a file in the media bin.",
    // worker status
    "Этот компьютер": "This computer",
    "Платные сервисы": "Paid services",
    // server-made media names
    "Мягкое кино (нейтральный)": "Soft cinema (neutral)",
    "Плёнка Kodak 2383 (тёплые света, холодные тени)": "Kodak 2383 film (warm highlights, cool shadows)",
    "Обсидиан (бирюзовые тени)": "Obsidian (teal shadows)",
    "не подключён": "not connected",
    "сек": "sec",
    "без объекта": "object removed",
    "без фона": "no background",
    "удаление фона (GPU)": "background removed (GPU)",
    "удаление фона": "background removal",
  };

  const tr = (s) => translate(s) ?? s;
  const PATTERNS = [
    [/^(\d+(?:[.,]\d+)?) с$/, (m, a) => `${a} s`],
    [/^(Видео|Звук|Текст|Голос|Музыка) (\d+)$/, (m, a, n) => `${tr(a)} ${n}`],
    [/^Нет связи с сервером консоли: (.*)$/, (m, a) => `No connection to the console server: ${a}`],
    [/^Кэш: (\d+) готовых результатов · ([\d.]+) МБ$/, (m, a, b) => `Cache: ${a} ready results · ${b} MB`],
    [/^Компьютер: CPU (\d+)% \((\d+) потоков\) · память ([\d.]+) из ([\d.]+) ГБ \((\d+)%\)$/,
      (m, a, b, c, d, e) => `Computer: CPU ${a}% (${b} threads) · memory ${c} of ${d} GB (${e}%)`],
    [/^Нагрузку не показать: (.*)$/, (m, a) => `Load unavailable: ${tr(a)}`],
    [/^CPU ([\d.]+)% · ([\d.]+) МБ$/, (m, a, b) => `CPU ${a}% · ${b} MB`],
    [/^· (.*), свободно (\d+) МБ$/, (m, a, b) => `· ${a}, ${b} MB free`],
    [/^· ответ (\d+) мс$/, (m, a) => `· response ${a} ms`],
    [/^Сохранено, но воркер (.*?): (.*)$/, (m, a, b) => `Saved, but the worker is ${tr(a)}: ${b}`],
    [/^Кэш очищен: удалено (\d+)$/, (m, a) => `Cache cleared: ${a} removed`],
    [/^не сохранено: (.*)$/, (m, a) => `not saved: ${a}`],
    [/^теги для (\d+) файлов через запятую: город, ночь, дубль$/, (m, a) => `comma-separated tags for ${a} files: city, night, take`],
    [/^теги для файла через запятую: город, ночь, дубль$/, () => "comma-separated tags for the file: city, night, take"],
    [/^Убрать «(.*)» из медиатеки\? Файл удалится из проекта\.$/s, (m, a) => `Remove “${a}” from the media bin? The file will be deleted from the project.`],
    [/^Сначала выдели клип на таймлайне \((.*)\)\.$/, (m, a) => `Select a clip on the timeline first (${tr(a)}).`],
    [/^«(.*)» поставлен на (\d+) стык\(ов\) дорожки (.*)\.$/, (m, a, n, t) => `“${tr(a)}” applied to ${n} cut(s) on track ${tr(t)}.`],
    [/^Готово: ([\d.]+) с голоса на дорожке «(.*)»\.$/, (m, a, t) => `Done: ${a} s of voice on track “${tr(t)}”.`],
    [/^Ошибка: (.*)$/s, (m, a) => `Error: ${tr(a)}`],
    [/^Готово \((.*)\): (.*)$/, (m, a, b) => `Done (${a === "генератор" ? "generator" : a}): ${b}`],
    [/^Не получилось: (.*)$/s, (m, a) => `Failed: ${tr(a)}`],
    [/^Проект: (.*)$/, (m, a) => `Project: ${a}`],
    [/^Готово: клип ([\d.]+) с на «(.*)»\.$/, (m, a, t) => `Done: a ${a} s clip on “${tr(t)}”.`],
    [/^Путь камеры: ([\d.]+) из ([\d.]+) с$/, (m, a, b) => `Camera path: ${a} of ${b} s`],
    [/^(.*) · крути мышкой, колесо — зум · ракурс и движение как в рендере, свет примерный$/,
      (m, a) => `${a} · drag to orbit, wheel to zoom · angle and motion match the render, light is approximate`],
    [/^Модель не открылась в браузере: (.*)$/, (m, a) => `The model did not open in the browser: ${a}`],
    [/^3D-окно не запустилось: (.*)$/, (m, a) => `The 3D view did not start: ${a}`],
    [/^Старт камеры: (.*)°, дистанция ×(.*), высота ×(.*)\.$/, (m, a, b, c) => `Camera start: ${a}°, distance ×${b}, height ×${c}.`],
    [/^Превью недоступны: (.*)$/, (m, a) => `Previews unavailable: ${a}`],
    [/^(\d+) карт\. · примерно (.*)$/, (m, a, b) => `${a} cards · about ${tr(b)}`],
    [/^Добавлено карточек: (\d+)\.$/, (m, a) => `Cards added: ${a}.`],
    [/^На «(.*)» нет клипов\.$/, (m, a) => `No clips on “${tr(a)}”.`],
    [/^Собрано из таймлайна: (\d+) карт\.$/, (m, a) => `Built from the timeline: ${a} cards.`],
    [/^Озвучиваю реплику (\d+) из (\d+)…$/, (m, a, b) => `Voicing line ${a} of ${b}…`],
    [/^Готово: (\d+) сцен на таймлайне, (.*)$/, (m, a, b) => `Done: ${a} scenes on the timeline, ${b.replace(/ · озвучено (\d+)/, " · voiced $1")}`],
    [/^нужно: (.*)$/, (m, a) => `needs: ${a.replace(/картин(ка|ки|ок)/g, "image(s)").replace(/ до /g, " to ")}`],
    [/^Выделено картинок: (\d+) \((.*)\) · (.*)$/s, (m, a, b, c) => `Images selected: ${a} (${b}) · ${tr(c)}`],
    [/^Картинки не выделены · (.*)$/, (m, a) => `No images selected · ${tr(a)}`],
    [/^Формат 9:16, в раскадровку добавлено сцен: (\d+)\. Проверь карточки и нажми «→ На таймлайн»\.$/,
      (m, a) => `Format 9:16, scenes added to the storyboard: ${a}. Review the cards and press “→ To timeline”.`],
    [/^Готово: на таймлайне (\d+) клип\(ов\) с (.*)\.$/, (m, a, b) => `Done: ${a} clip(s) on the timeline from ${b}.`],
    [/^Рецепт не выполнен: (.*)$/s, (m, a) => `Recipe failed: ${tr(a)}`],
    [/^(.*) · клип выбран$/, (m, a) => `${tr(a)} · clip selected`],
    [/^версией v(\d+) в клипе \(сравни «⇆ Сравнить A\/B»\)$/, (m, a) => `as version v${a} in the clip (see “⇆ Compare A/B”)`],
    [/^Готово: «(.*)» (.*)$/s, (m, a, b) => `Done: “${a}” ${b.replace(/версией v(\d+) в клипе \(сравни «⇆ Сравнить A\/B»\)/, "as version v$1 in the clip (see “⇆ Compare A/B”)")
      .replace("в медиатеке", "in the media bin").replace(" · взято из кэша, без пересчёта", " · taken from cache, no recompute")
      .replace(/GPU-воркер не готов \((.*?)\) — нарисовал Hugging Face Space/s, "GPU worker not ready ($1) — drawn by the Hugging Face Space")
      .replace(/ · (воркер|Hugging Face Space) · (.*?) · ([\d.]+) с/, (x, w, mdl, s) => ` · ${w === "воркер" ? "worker" : w} · ${mdl} · ${s} s`)
      .replace(" · 3D-модель в медиатеке: открой вкладку «3D», чтобы снять облёт", " · 3D model is in the media bin: open the “3D” tab to render an orbit")}`],
    [/^Кадров разложено: (\d+), по ([\d.]+) с на «(.*)» \(([\d.]+) с\)\. Пробел — посмотреть\.$/,
      (m, a, b, t, c) => `Frames laid out: ${a}, ${b} s each on “${tr(t)}” (${c} s). Press Space to watch.`],
    [/^Загружаю кадры: (\d+)…$/, (m, a) => `Loading frames: ${a}…`],
    [/^Новый темп: ([\d.]+) с на кадр\.$/, (m, a) => `New timing: ${a} s per frame.`],
    [/^(.*) — двойной клик удалит$/, (m, a) => `${tr(a)} — double-click to delete`],
    [/^Переход: (.*)$/, (m, a) => `Transition: ${tr(a)}`],
    [/^(.*) · назад$/, (m, a) => `${tr(a)} · reversed`],
    [/^Звук: (.*)$/, (m, a) => `Audio: ${a}`],
    [/^Маркер (\d+)$/, (m, a) => `Marker ${a}`],
    [/^Удалить дорожку «(.*)»$/, (m, a) => `Delete track “${tr(a)}”`],
    [/^Выбрано клипов: (\d+)$/, (m, a) => `Clips selected: ${a}`],
    [/^Исходник (.*)\. Края клипа на таймлайне тоже тянутся мышкой\.$/, (m, a) => `Source ${a}. Clip edges on the timeline can also be dragged.`],
    [/^A = без LUT · B = (.*) (\d+)% \(точно как в экспорте\)$/, (m, a, b) => `A = no LUT · B = ${a} ${b}% (exactly as on export)`],
    [/^A = v(\d+) \(в монтаже\) · (.*)$/, (m, a, b) => `A = v${a} (in the edit) · ${b}`],
    [/^Ролик (.*), (\d+)×(\d+), (.*) кадр\/с\. Файл появится в папке out\/\.$/, (m, a, w, h, f) => `Video ${a}, ${w}×${h}, ${f} fps. The file will appear in the out/ folder.`],
    [/^Печать не поставлена: (.*)$/s, (m, a) => `Seal not recorded: ${a}`],
    [/^(Эта версия файла уже запечатана|Печать поставлена): (.*) · SHA-256 (\S+) · сверка байтов: (совпадают|НЕ совпадают)(.*)$/s,
      (m, h, p, sha, v, rest) => `${tr(h)}: ${p} · SHA-256 ${sha} · byte check: ${v === "совпадают" ? "match" : "DO NOT match"}${rest
        .replace(/^ · предыдущая версия: (\S+)/, " · previous version: $1").replace(/\. (.*)$/s, (x, hon) => `. ${tr(hon)}`)}`],
    [/^Проверка не выполнена: (.*)$/s, (m, a) => `Check failed: ${a}`],
    [/^Проверка: (файл побайтно тот же, что при печати|файл ИЗМЕНЁН после печати) · (.*?)\. (.*)$/s,
      (m, v, p, hon) => `Check: ${v.startsWith("файл побайтно") ? "the file is byte-identical to the sealed one" : "the file was CHANGED after sealing"} · ${p}. ${tr(hon)}`],
    [/^Готово: (.*) · ([\d.]+) с · (\d+)×(\d+) · ([\d.]+) МБ(.*)$/s, (m, f, d, w, h, mb, rest) => `Done: ${f} · ${d} s · ${w}×${h} · ${mb} MB${rest
      .replace(" · со звуком", " · with audio").replace("x264 (процессор)", "x264 (CPU)").replace(/, ([\d.]+) с/, ", $1 s")
      .replace("QuickSync недоступен на этом компьютере — собрал обычным кодировщиком (x264)", "QuickSync is not available on this computer — built with the normal encoder (x264)")
      .replace(/QuickSync не справился \((.*)\) — пересобрал обычным кодировщиком \(x264\)/s, "QuickSync failed ($1) — rebuilt with the normal encoder (x264)")}`],
    [/^Экспорт не удался: (.*)$/s, (m, a) => `Export failed: ${tr(a)}`],
    [/^Экспорт: ([\d.]+) из ([\d.]+) сек$/, (m, a, b) => `Export: ${a} of ${b} s`],
    [/^В ролике тишина — мастер (.*) LUFS делать не из чего\. Добавь музыку или голос\.$/,
      (m, a) => `The video is silent — nothing to master to ${a} LUFS. Add music or voice.`],
    [/^Проверка качества (пройдена \((\d+) проверок\)|НЕ пройдена: жёстких ошибок (\d+)) · громкость (.*) LUFS · пик (.*) dBTP · отчёт (\S+)(.*)$/s,
      (m, h, n, f, l, p, rep, rest) => `${n ? `Quality check passed (${n} checks)` : `Quality check FAILED: ${f} hard errors`} · loudness ${l} LUFS · peak ${p} dBTP · report ${rep}${rest}`],
    [/^QuickSync не справился \((.*)\) — пересобрал обычным кодировщиком \(x264\)$/s, (m, a) => `QuickSync failed (${a}) — rebuilt with the normal encoder (x264)`],
    [/^(.*) \((жен|муж)\.\)$/, (m, a, g) => `${a} (${g === "жен" ? "female" : "male"})`],
    [/^граф из workflows\/ · нод: (\d+) · (.*)$/s, (m, a, b) => `graph from workflows/ · nodes: ${a} · ${tr(b)}`],
    [/^Нода (\d+) из (\d+): (.*)$/, (m, a, b, c) => `Node ${a} of ${b}: ${c}`],
    [/^Картинка по тексту: рисую на воркере \((.*)\)…$/, (m, a) => `Text to picture: drawing on the worker (${a})…`],
    [/^(?:GPU-воркер не готов \((.*)\) — )?рисую на Hugging Face Space (\S+) \(бесплатная общая очередь\)…$/s,
      (m, a, b) => `${a ? `GPU worker not ready (${a}) — ` : ""}drawing on the Hugging Face Space ${b} (free shared queue)…`],
    [/^Hugging Face Space (\S+) отказал: (.*)$/s, (m, a, b) => `Hugging Face Space ${a} refused: ${b}`],
    [/^GPU-воркер не готов: (.*)$/s, (m, a) => `GPU worker not ready: ${a}`],
    [/^Опиши картинку: от 3 до 1000 символов \(лучше по-английски\)$/, () => "Describe the picture: 3 to 1000 characters (English works best)"],
    [/^Картинка по тексту считается в сети \(GPU-воркер или Hugging Face Space\)\. Включён режим «Локально» — переключи на «Бесплатно»$/,
      () => "Text to picture runs online (GPU worker or Hugging Face Space). “Local” mode is on — switch to “Free”"],
    [/^Интернет: ON · (.*)$/, (m, a) => `Internet: ON · ${a === "онлайн" ? "online" : a}`],
    [/^Кадр: (\d+)×(\d+), (.*) кадр\/с\. Формат и качество меняются сверху\.$/, (m, w, h, f) => `Frame: ${w}×${h}, ${f} fps. Format and quality are set at the top.`],
    [/^клипов: (\d+)$/, (m, a) => `clips: ${a}`],
    [/^файлов: (\d+)$/, (m, a) => `files: ${a}`],
    [/^память (\d+)%$/, (m, a) => `memory ${a}%`],
    [/^QuickSync нет$/, () => "QuickSync no"],
    [/^удаление фона (✓|нет rembg)$/, (m, a) => `background removal ${a === "✓" ? a : "no rembg"}`],
    [/^(.*), свободно (\d+) МБ$/, (m, a, b) => `${a}, ${b} MB free`],
    [/^ответ (\d+) мс$/, (m, a) => `response ${a} ms`],
    [/^края до (.*)$/, (m, a) => `edges to ${a}`],
    [/^Дорисовываю края до (.*)…$/, (m, a) => `Extending edges to ${a}…`],
    [/^Озвучка \((.*?)\): (.*)$/s, (m, a, b) => `Voice-over (${a}): ${b}`],
    [/^(.*) ☁$/, (m, a) => (translate(a) == null ? null : `${translate(a)} ☁`)],
    [/^(.*):$/, (m, a) => (Object.prototype.hasOwnProperty.call(EXACT, a) ? `${EXACT[a]}:` : null)],
  ];

  function translateOne(t) {
    if (Object.prototype.hasOwnProperty.call(EXACT, t)) return EXACT[t];
    for (const [re, fn] of PATTERNS) {
      const m = t.match(re);
      if (m) {
        const out = fn(...m);
        if (out != null) return out;
      }
    }
    return null;
  }

  function translate(raw) {
    if (!raw || !CYR.test(raw)) return null;
    const t = raw.replace(/\s+/g, " ").trim();
    const whole = translateOne(t);
    if (whole != null) return whole;
    if (!t.includes("·")) return null;
    const lead = t.startsWith("· ") ? "· " : "";
    const parts = (lead ? t.slice(2) : t).split(" · ");
    let hit = false;
    const out = parts.map((p) => {
      if (!CYR.test(p)) return p;
      const x = translateOne(p);
      if (x == null) return p;
      hit = true;
      return x;
    });
    return hit ? lead + out.join(" · ") : null;
  }

  function wrapSpace(raw, out) {
    const lead = raw.match(/^\s*/)[0];
    const tail = raw.match(/\s*$/)[0];
    return lead + out + tail;
  }

  let enabled = false;
  const roots = () => ROOTS.map((sel) => document.querySelector(sel)).filter(Boolean);

  function doText(node) {
    const v = node.nodeValue;
    if (!v || !CYR.test(v)) return;
    const p = node.parentNode;
    if (p && (p.nodeName === "SCRIPT" || p.nodeName === "STYLE" || p.nodeName === "TEXTAREA")) return;
    const out = translate(v);
    if (out == null) return;
    node.__tlRu = v;
    node.nodeValue = wrapSpace(v, out);
    node.__tlEn = node.nodeValue;
  }

  function doAttrs(el) {
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (!v || !CYR.test(v)) continue;
      const out = translate(v);
      if (out == null) continue;
      el.__tlRuAttr = el.__tlRuAttr || {};
      el.__tlRuAttr[a] = v;
      el.setAttribute(a, out);
    }
  }

  function walk(n) {
    if (n.nodeType === 3) return doText(n);
    if (n.nodeType !== 1) return;
    doAttrs(n);
    const it = document.createTreeWalker(n, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let c = it.nextNode();
    while (c) {
      if (c.nodeType === 3) doText(c); else doAttrs(c);
      c = it.nextNode();
    }
  }

  function restore(n) {
    const it = document.createTreeWalker(n, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let c = n;
    while (c) {
      if (c.nodeType === 3) {
        if (c.__tlRu !== undefined && c.nodeValue === c.__tlEn) c.nodeValue = c.__tlRu;
        delete c.__tlRu; delete c.__tlEn;
      } else if (c.__tlRuAttr) {
        for (const [a, v] of Object.entries(c.__tlRuAttr)) c.setAttribute(a, v);
        delete c.__tlRuAttr;
      }
      c = it.nextNode();
    }
  }

  const obs = new MutationObserver((recs) => {
    if (!enabled) return;
    for (const r of recs) {
      if (r.type === "childList") r.addedNodes.forEach(walk);
      else if (r.type === "characterData") doText(r.target);
      else if (r.type === "attributes") doAttrs(r.target);
    }
  });

  function sync() {
    const els = roots();
    if (!els.length) return;
    const want = (document.documentElement.lang || "ru").toLowerCase().slice(0, 2) !== "ru";
    if (want === enabled) return;
    enabled = want;
    if (want) {
      for (const el of els) {
        walk(el);
        obs.observe(el, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
      }
    } else {
      obs.disconnect();
      els.forEach(restore);
    }
  }

  const nativeConfirm = window.confirm.bind(window);
  const nativePrompt = window.prompt.bind(window);
  window.confirm = (msg) => nativeConfirm(enabled ? tr(String(msg ?? "")) : msg);
  window.prompt = (msg, def) => nativePrompt(enabled ? tr(String(msg ?? "")) : msg, def);

  window.tlI18n = { translate, enabled: () => enabled, sync };
  new MutationObserver(sync).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", sync);
  else sync();
})();
