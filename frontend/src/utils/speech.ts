import type {
  BatchJobResponse,
  DetectionRecordResponse,
  ImageComparisonResponse,
} from '../types/api';
import { assessDetectionHazards } from '../data/aquaAwareness';

export function isSpeechSupported(): boolean {
  return typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined';
}

export function stopSpeaking(): void {
  if (!isSpeechSupported()) return;
  try {
    window.speechSynthesis.cancel();
  } catch {
    // ignore speech engine cancellation errors
  }
}

export function speakText(
  text: string,
  options?: {
    rate?: number;
    onStart?: () => void;
    onEnd?: () => void;
  },
): boolean {
  if (!isSpeechSupported() || !text.trim()) {
    options?.onEnd?.();
    return false;
  }

  try {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'en-US';
    utterance.rate = Math.min(1.5, Math.max(0.7, options?.rate ?? 1.0));
    utterance.pitch = 1.0;

    let ended = false;
    const finish = () => {
      if (ended) return;
      ended = true;
      options?.onEnd?.();
    };

    utterance.onstart = () => options?.onStart?.();
    utterance.onend = finish;
    utterance.onerror = finish;

    window.speechSynthesis.speak(utterance);
    return true;
  } catch {
    options?.onEnd?.();
    return false;
  }
}

export function buildDetectionAnnouncement(record: DetectionRecordResponse): string {
  const mediaLabel = record.media_type === 'video' ? 'video' : 'image';
  const count = record.total_detections;
  const confPct = Math.round(record.confidence_threshold * 100);

  if (count === 0) {
    return `${mediaLabel} scan complete for ${record.media_filename}. No supported objects detected above ${confPct} percent confidence.`;
  }

  const classBreakdown = Object.entries(record.class_counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4)
    .map(([cls, n]) => `${n} ${cls.replaceAll('_', ' ')}`)
    .join(', ');

  const topItem = [...record.items].sort((a, b) => b.confidence - a.confidence)[0];
  const topClause = topItem
    ? ` Highest confidence is ${topItem.class_name.replaceAll('_', ' ')} at ${Math.round(topItem.confidence * 100)} percent.`
    : '';

  const wasteCount = record.items.filter((i) => i.category === 'Waste & Pollution').length;
  const wasteClause =
    wasteCount > 0 ? ` Alert: ${wasteCount} marine waste ${wasteCount === 1 ? 'item' : 'items'} detected.` : '';

  const hazards = assessDetectionHazards(record.items);
  const hazardClause = hazards.hasHazard ? ` ${hazards.voicePhrase}` : '';

  const trackClause =
    record.media_type === 'video' && record.video_analytics
      ? ` Estimated ${record.video_analytics.estimated_unique_tracks} unique tracked objects.`
      : '';

  return `Detected ${count} ${count === 1 ? 'object' : 'objects'} in ${record.media_filename}: ${classBreakdown}.${topClause}${trackClause}${wasteClause}${hazardClause}`;
}

export function buildBatchAnnouncement(batch: BatchJobResponse): string {
  const totalDet = batch.stats.total_detections;
  const completedCount = batch.stats.successful_images;
  const topClasses = Object.entries(batch.stats.class_counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([cls, n]) => `${n} ${cls.replaceAll('_', ' ')}`)
    .join(', ');

  if (totalDet === 0) {
    return `Batch complete across ${completedCount} images. No objects detected.`;
  }
  return `Batch analysis complete across ${completedCount} images. Total ${totalDet} objects detected: ${topClasses}.`;
}

export function buildComparisonAnnouncement(cmp: ImageComparisonResponse): string {
  return `Image comparison complete. Image A has ${cmp.total_a} detections and Image B has ${cmp.total_b} detections. ${cmp.change_summary}`;
}
