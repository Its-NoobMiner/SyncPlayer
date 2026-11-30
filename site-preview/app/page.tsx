import Link from "next/link";

const releases = "https://github.com/Its-NoobMiner/SyncPlayer/releases";

export default function Landing() {
  return <main className="landing shell">
    <nav className="topbar">
      <Link className="brand" href="/"><span className="mark" aria-hidden>▶</span>SyncPlayer</Link>
      <div className="navlinks"><a href={releases}>Downloads ↗</a><Link href="/admin">Admin preview</Link></div>
    </nav>
    <section className="hero">
      <div>
        <p className="eyebrow">WINDOWS / ANDROID / WEB</p>
        <h1>Watch together.<br/><span>Stay in sync.</span></h1>
        <p className="lede">Create a room, share the code and watch with friends. Play your own files, switch audio and subtitle tracks, and keep everyone on the same timeline.</p>
        <div className="actions"><a href="https://web.sync.sculkmc.ir/" className="button primary">Open web player ↗</a><a href={releases} className="button">View downloads</a></div>
      </div>
      <section className="room-art" aria-label="Illustration of a synced playback room">
        <div className="room-top"><span>Playback room</span><span className="pill">● In sync</span></div>
        <div className="room-screen"><span aria-hidden>▶</span></div>
        <div className="room-progress"><i/></div>
        <div className="room-top"><span>Windows · Android · Web</span><span>24:18 / 42:06</span></div>
      </section>
    </section>
    <section className="persian" dir="rtl" lang="fa">
      <h2>با هم فیلم ببینید، از هر دستگاهی</h2>
      <p>اتاق بسازید، کد اتاق را بفرستید و فیلم را روی دستگاه‌های خودتان هم‌زمان پخش کنید. ترک صدا، زیرنویس و ظاهر پلیر دست خودتان است.</p>
    </section>
  </main>;
}
