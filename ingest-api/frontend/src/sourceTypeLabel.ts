// Shared label formatting for `source_type` values across the Dashboard,
// ActivityChart, and History views. The three known types predate the
// open-ended source_type model and keep their established labels, which
// don't follow the generic capitalization rule (e.g. "WiFi" isn't what
// naive title-casing of "wifi" would produce).
const KNOWN_LABELS: Record<string, string> = {
  wifi: 'WiFi',
  ble: 'Bluetooth',
  tpms: 'TPMS',
  rf: 'Radio Frequency',
}

/** Generic fallback for a source_type with no curated label: short,
 * underscore-free strings (e.g. "rf") read as acronyms and are uppercased
 * wholesale; anything else is split on underscores and title-cased word by
 * word (e.g. "weather_station" -> "Weather Station"). */
function formatGenericSourceType(sourceType: string): string {
  if (!sourceType.includes('_') && sourceType.length <= 3) {
    return sourceType.toUpperCase()
  }
  return sourceType
    .split('_')
    .filter(Boolean)
    .map((word) => word[0].toUpperCase() + word.slice(1))
    .join(' ')
}

export function formatSourceType(sourceType: string): string {
  return KNOWN_LABELS[sourceType] ?? formatGenericSourceType(sourceType)
}
