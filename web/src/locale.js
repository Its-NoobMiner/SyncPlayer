/* Runtime adapter for the exact shared Windows/Android strings catalog. */
const originals = new WeakMap();
const fallback = {
  'ورود به اتاق یا ساخت اتاق جدید': 'Join a room or create a new one',
  'ورود به Sync Player': 'Join Sync Player',
  'نام نمایشی و کد اتاق رو وارد کن.': 'Enter your display name and room code.',
  'برای ورود به اتاق عمومی، درخواست بده.': 'Request to join a public room.',
  'اتاق': 'Room',
  'فیلمی انتخاب نشده': 'No movie selected',
  'فایل خودت یا لینک مستقیم فیلم رو باز کن.': 'Open a local movie file or a direct link.',
  'اعضا و گفتگو': 'Members & chat',
  'انتخاب منبع فیلم': 'Choose a movie source',
  'فاصله مهم نیست،': 'Distance doesn’t matter,',
  'با هم فیلم ببین.': 'watch together.',
  'یه اتاق بساز یا با کد دوستت وارد شو؛ از هر دستگاهی، دقیقاً همون لحظه رو تماشا کن.': 'Create a room or join with a friend’s code. Watch the same moments on any device.',
  'هماهنگ با ویندوز و اندروید': 'Works with Windows and Android',
  'تماس صوتی داخل اتاق': 'Voice chat in your room',
  'اینجا می‌تونی به اتاق‌های عمومی درخواست ورود بدی': 'Request to join a public watch room',
  'آمادهٔ اتصال': 'Ready to connect',
  'تغییر زبان': 'Change language',
  'تنظیمات': 'Settings',
  'میکروفن': 'Microphone',
  'قطع صدای اعضا': 'Deafen',
  'با دوستات فیلم ببین': 'Watch movies with friends',
  'برای شروع فقط اسمت رو بنویس.': 'Enter your name to get started.',
  'چی صدات کنیم؟': 'What should we call you?',
  'ورود به اتاق': 'Join room',
  'ساخت اتاق': 'Create room',
  'کدی که دوستت فرستاده': 'Room code from your friend',
  'ظرفیت اتاق': 'Room capacity',
  'اتاق عمومی': 'Public room',
  'دوستات می‌تونن اتاقت رو توی فهرست ببینن و درخواست ورود بدن.': 'People can find your room and request to join.',
  'ساخت اتاق جدید': 'Create a new room',
  'اتاق‌های عمومی': 'Public rooms',
  'تازه‌سازی': 'Refresh',
  'فعلاً اینجا خبری نیست': 'Nothing here yet',
  'هنوز اتاق عمومی‌ای ساخته نشده. می‌تونی اولین نفر باشی!': 'No public rooms yet. You can create the first one!',
  'نمایش اتاق‌های بیشتر': 'Load more rooms',
  'آخرین اتاقت': 'Your last room',
  'اتاق قبلی': 'Previous room',
  'ورود دوباره': 'Rejoin',
  'اتاق تماشا': 'Watch room',
  'منتظر انتخاب فیلم…': 'Waiting for a movie…',
  'انتخاب فیلم': 'Choose movie',
  'خروج از اتاق': 'Leave room',
  'هماهنگ‌سازی پخش نیاز به بررسی داره.': 'Playback needs to be synced.',
  'در انتظار فیلم': 'Waiting for movie',
  'هنوز فیلمی انتخاب نشده': 'No movie selected yet',
  'فایل هر نفر روی دستگاه خودش می‌مونه': 'Everyone keeps their own movie file',
  'اتاق شما': 'Your room',
  'کد دعوت': 'Invite code',
  'اعضا': 'Members',
  'گفتگو': 'Chat',
  'آماده برای تماشا': 'Ready to watch',
  'منتظر ورود بقیه هستیم…': 'Waiting for your friends…',
  'درخواست‌های ورود': 'Join requests',
  'جای سازندهٔ اتاق نگه داشته شده.': 'A seat is reserved for the room founder.',
  'اولین پیام مال تو!': 'Send the first message!',
  'یه سلام به بقیه بده 👋': 'Say hi to everyone 👋',
  'پاسخ به پیام': 'Reply to message',
  'لغو پاسخ': 'Cancel reply',
  'پیامت رو بنویس…': 'Write a message…',
  'اتصال به سرور': 'Server connection',
  'چی ببینیم؟': 'What shall we watch?',
  'فایل محلی': 'Local file',
  'لینک مستقیم': 'Direct link',
  'فایل خودت رو انتخاب کن': 'Choose your own file',
  'لینک فیلم رو وارد کن': 'Enter a movie URL',
  'از پلیر رسمی یوتیوب': 'Official YouTube player',
  'آدرس ویدیو': 'Video URL',
  'همهٔ اعضای اتاق': 'Everyone in the room',
  'فقط دستگاه من': 'Only this device',
  'باز کردن لینک': 'Open link',
  'زیرنویس جدا داری؟': 'Have a separate subtitle?',
  'فایل SRT یا VTT رو از دستگاهت باز کن.': 'Choose an SRT or VTT subtitle from your device.',
  'انتخاب زیرنویس': 'Choose subtitle',
  'صدای فیلم': 'Movie audio',
  'بلندی صدا': 'Movie volume',
  'این مقدار فقط روی همین دستگاه اثر می‌ذاره.': 'This only changes the sound on your device.',
  'دستگاه خروجی': 'Output device',
  'خروجی پیش‌فرض سیستم': 'System default',
  'ظاهر زیرنویس': 'Subtitle appearance',
  'اندازهٔ متن': 'Text size',
  'زیرنویس رو همون‌جوری که راحتی ببین.': 'Set subtitles to a size that feels comfortable.',
  'پس‌زمینهٔ زیرنویس': 'Subtitle background',
  'تماس صوتی': 'Voice chat',
  'میکروفن موقع ورود به اتاق خاموشه و با اجازهٔ خودت روشن می‌شه.': 'The microphone starts off and only activates when you choose.',
  'تنظیمات صدا': 'Audio settings',
  'صدای اعضا': 'Room voice',
  'خروجی صدای گفتگو': 'Voice output',
  'میکروفن پیش‌فرض سیستم': 'Default microphone',
  'فعلاً کسی منتظر ورود نیست.': 'No one is waiting to join.',
  'عضو اتاق': 'Room member',
  'آمادهٔ تماشا': 'Ready to watch',
  'صدای این عضو': 'This member volume',
  'اجازهٔ کنترل فیلم': 'Playback control permission',
  'پخش، مکث و جابه‌جایی فیلم': 'Play, pause and seek',
  'اجازهٔ صحبت': 'Speaking permission',
  'روشن‌کردن میکروفن در اتاق': 'Use microphone in room',
  'ذخیرهٔ دسترسی‌ها': 'Save permissions',
  'درخواستت فرستاده شد!': 'Request sent!',
  'منتظریم میزبان اجازهٔ ورود بده…': 'Waiting for the host to approve…',
  'لغو درخواست': 'Cancel request',
  'درخواست ورود': 'Request to join',
  'قبول': 'Accept',
  'رد': 'Decline',
  'بستن': 'Close',
  'پاسخ': 'Reply',
  'کنترل فیلم': 'Playback control',
  'اجازهٔ صحبت': 'Speaking permission',
};
export function applyLanguage(language, catalog = null) {
  const dictionary = new Map(Object.entries(fallback));
  if (catalog && typeof catalog === 'object') {
    for (const item of Object.values(catalog)) {
      if (item && typeof item.fa === 'string' && typeof item.en === 'string' && !dictionary.has(item.fa)) dictionary.set(item.fa, item.en);
    }
  }
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (['SCRIPT', 'STYLE'].includes(node.parentElement?.tagName)) continue;
    // User messages, names and filenames are content, never translation keys.
    if (node.parentElement?.closest('#chat-messages,#member-list,#room-name,#media-title,.directory-room__details,.glass-toast,.track-popover')) continue;
    if (!originals.has(node)) originals.set(node, node.data);
    const base = originals.get(node);
    const trimmed = base.trim();
    if (!trimmed) continue;
    const replacement = language === 'en' ? dictionary.get(trimmed) : trimmed;
    if (replacement) node.data = base.replace(trimmed, replacement);
  }
  for (const element of document.querySelectorAll('[placeholder],[title],[aria-label]')) {
    for (const attribute of ['placeholder', 'title', 'aria-label']) {
      const value = element.getAttribute(attribute);
      if (!value) continue;
      const baseline = 'faOriginal' + attribute.replace('-', '');
      if (!element.dataset[baseline]) element.dataset[baseline] = value;
      const origin = element.dataset[baseline];
      element.setAttribute(attribute, language === 'en' ? (dictionary.get(origin) || origin) : origin);
    }
  }
}
