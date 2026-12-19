import { Clock, Compass, Database, MapPin, ShieldAlert, ShieldCheck } from 'lucide-react';

export function AboutPage() {
  return (
    <div className="mx-auto max-w-4xl space-y-7">
      <header className="cp-section-forest p-6 sm:p-8 lg:p-10">
        <span className="inline-flex items-center gap-1.5 text-[12px] font-medium uppercase tracking-[0.14em] text-[var(--hero-muted)]">
          <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent-terracotta)]" />
          Methodology &amp; Transparency
        </span>
        <h1 className="mt-2.5 cp-page-title text-[var(--hero-text)]">
          About ClearPlay &amp; Methodology
        </h1>
        <p className="mt-3 max-w-2xl text-[15px] sm:text-[16px] leading-[1.65] text-[var(--hero-muted)]">
          ClearPlay helps cricket teams evaluate nearby cricket grounds using current air-quality observations, weather context, and explicit evidence quality metrics—without hiding missing data or overstating certainty.
        </p>
      </header>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <section className="cp-card-sage p-5 sm:p-6 space-y-2.5">
          <h2 className="cp-card-title text-[var(--text-heading)] flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--bg-card)] border border-[var(--border-subtle)] text-[var(--accent-primary)]">
              <Compass className="h-4 w-4" />
            </span>
            Why Nearby AQI Stations Matter
          </h2>
          <p className="text-[14px] sm:text-[15px] leading-[1.65] text-[var(--text-secondary)]">
            Air quality varies significantly across neighborhoods due to traffic corridors, industrial zones, and wind dispersion. Ground-level assessments are only as representative as the nearest active monitoring station(s).
          </p>
        </section>

        <section className="cp-card p-5 sm:p-6 space-y-2.5">
          <h2 className="cp-card-title text-[var(--text-heading)] flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] text-[var(--accent-primary)]">
              <MapPin className="h-4 w-4" />
            </span>
            Ground-to-Station Distance
          </h2>
          <p className="text-[14px] sm:text-[15px] leading-[1.65] text-[var(--text-secondary)]">
            ClearPlay computes great-circle (Haversine) distance between each cricket ground’s coordinates and surrounding monitoring stations. Closer stations carry higher spatial relevance; distant stations reduce evidence confidence.
          </p>
        </section>
      </div>

      {/* Freshness & Confidence Thresholds */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <section className="cp-card p-5 sm:p-6 space-y-3.5">
          <h2 className="cp-card-title text-[var(--text-heading)] flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] text-[var(--accent-primary)]">
              <Clock className="h-4 w-4" />
            </span>
            Reading Freshness Classification
          </h2>
          <ul className="space-y-2.5 text-[14px] text-[var(--text-main)]">
            <li className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
              <span className="font-medium text-[var(--badge-good-text)]">Fresh</span>
              <span className="text-[var(--text-secondary)] tabular-nums">0 – 30 minutes</span>
            </li>
            <li className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
              <span className="font-medium text-[var(--badge-mod-text)]">Aging</span>
              <span className="text-[var(--text-secondary)] tabular-nums">&gt; 30 – 60 minutes</span>
            </li>
            <li className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
              <span className="font-medium text-[var(--badge-poor-text)]">Stale</span>
              <span className="text-[var(--text-secondary)] tabular-nums">&gt; 1 – 3 hours</span>
            </li>
            <li className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
              <span className="font-medium text-[var(--badge-sev-text)]">Very stale</span>
              <span className="text-[var(--text-secondary)] tabular-nums">&gt; 3 hours</span>
            </li>
            <li className="flex items-center justify-between">
              <span className="font-medium text-[var(--text-secondary)]">Unknown</span>
              <span className="text-[var(--text-secondary)]">Missing or invalid timestamp</span>
            </li>
          </ul>
        </section>

        <section className="cp-card p-5 sm:p-6 space-y-3.5">
          <h2 className="cp-card-title text-[var(--text-heading)] flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] text-[var(--accent-primary)]">
              <ShieldCheck className="h-4 w-4" />
            </span>
            Evidence Confidence Levels
          </h2>
          <p className="text-[14px] leading-[1.6] text-[var(--text-secondary)]">
            Confidence combines station proximity, reading freshness, pollutant completeness, and multi-station agreement.
          </p>
          <ul className="space-y-2.5 text-[14px] text-[var(--text-main)]">
            <li className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
              <span className="font-medium text-[var(--badge-good-text)]">High</span>
              <span className="text-[var(--text-secondary)] tabular-nums">80 – 100</span>
            </li>
            <li className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
              <span className="font-medium text-[var(--badge-mod-text)]">Medium</span>
              <span className="text-[var(--text-secondary)] tabular-nums">55 – 79</span>
            </li>
            <li className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-2">
              <span className="font-medium text-[var(--badge-poor-text)]">Low</span>
              <span className="text-[var(--text-secondary)] tabular-nums">30 – 54</span>
            </li>
            <li className="flex items-center justify-between">
              <span className="font-medium text-[var(--badge-sev-text)]">Insufficient</span>
              <span className="text-[var(--text-secondary)] tabular-nums">Below 30</span>
            </li>
          </ul>
        </section>
      </div>

      <section className="cp-panel-sage p-5 sm:p-6 space-y-3.5">
        <h2 className="cp-card-title text-[var(--text-heading)] flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--bg-card)] border border-[var(--border-subtle)] text-[var(--accent-terracotta)]">
            <ShieldAlert className="h-4 w-4" />
          </span>
          Suitability vs. Confidence &amp; Key Limitations
        </h2>
        <div className="space-y-3 text-[14px] sm:text-[15px] leading-[1.65] text-[var(--text-secondary)]">
          <p>
            <strong className="text-[var(--text-main)] font-semibold">Environmental suitability is not confidence:</strong>{' '}
            A ground can have a low AQI reading (good air) with <em>Low</em> confidence if the nearest station is far away or stale. Conversely, a ground can have <em>High</em> confidence with <em>Severe</em> AQI when a nearby fresh station confirms poor air.
          </p>
          <p>
            <strong className="text-[var(--text-main)] font-semibold">Current conditions are not forecasts:</strong>{' '}
            Observed AQI reflects recent measurements at the station’s last update timestamp. Wind shifts, evening temperature inversions, or local traffic can change air quality during a practice session, so ClearPlay never guarantees conditions for the duration of play.
          </p>
          <p className="flex items-start gap-2 pt-1">
            <Database className="h-4 w-4 shrink-0 mt-1 text-[var(--accent-primary)]" />
            <span>
              <strong className="text-[var(--text-main)] font-semibold">Data sources:</strong> Ground locations and access metadata come from the ClearPlay ground registry; air quality observations are ingested from CPCB / Open Government Data (data.gov.in) monitoring feeds. Missing values are always shown as unavailable rather than zero.
            </span>
          </p>
        </div>
      </section>
    </div>
  );
}
