"use client";

import { useEffect, useState, useCallback } from "react";
import {
  fetchNotes,
  fetchReviewDue,
  createNote,
  updateNote,
  deleteNote,
} from "@/lib/api";
import type { DecisionNote, NoteCreate, NoteType, NoteUpdate } from "@/types";
import { Card, CardHeader, CardBody } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState, ErrorBanner } from "@/components/ui/EmptyState";
import { formatDistanceToNow } from "date-fns";
import clsx from "clsx";

// ── helpers ───────────────────────────────────────────────────────────────────

type BadgeVariant = "default" | "indigo" | "green" | "red" | "yellow" | "orange" | "blue" | "purple" | "gray";

function noteTypeVariant(noteType: string): BadgeVariant {
  switch (noteType) {
    case "observation": return "blue";
    case "decision":    return "indigo";
    case "hypothesis":  return "purple";
    case "mistake":     return "red";
    case "review":      return "yellow";
    default:            return "gray";
  }
}

function noteTypeLabel(noteType: string): string {
  switch (noteType) {
    case "observation": return "наблюдение";
    case "decision":    return "решение";
    case "hypothesis":  return "гипотеза";
    case "mistake":     return "ошибка";
    case "review":      return "обзор";
    default:            return noteType;
  }
}

const NOTE_TYPES: NoteType[] = ["observation", "decision", "hypothesis", "mistake", "review"];

function fmtDate(iso: string) {
  try {
    return formatDistanceToNow(new Date(iso), { addSuffix: true });
  } catch {
    return iso;
  }
}

// ── NoteModal ─────────────────────────────────────────────────────────────────

interface NoteModalProps {
  initial?: DecisionNote | null;
  onSave: (data: NoteCreate | NoteUpdate) => Promise<void>;
  onClose: () => void;
  saving: boolean;
  error: string | null;
}

function NoteModal({ initial, onSave, onClose, saving, error }: NoteModalProps) {
  const [noteType, setNoteType] = useState<NoteType>(initial?.note_type ?? "observation");
  const [title, setTitle] = useState(initial?.title ?? "");
  const [content, setContent] = useState(initial?.content ?? "");
  const [assetSymbol, setAssetSymbol] = useState(initial?.asset_symbol ?? "");
  const [tagsRaw, setTagsRaw] = useState((initial?.tags ?? []).join(", "));
  const [reviewAt, setReviewAt] = useState(
    initial?.review_at ? initial.review_at.slice(0, 16) : ""
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const tags = tagsRaw
      .split(",")
      .map((t) => t.trim().toLowerCase())
      .filter(Boolean);
    const payload: NoteCreate | NoteUpdate = {
      note_type: noteType,
      title: title.trim(),
      content: content.trim(),
      ...(assetSymbol.trim() ? { asset_symbol: assetSymbol.trim().toUpperCase() } : {}),
      tags,
      review_at: reviewAt ? new Date(reviewAt).toISOString() : null,
    };
    await onSave(payload);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
      <div className="relative w-full max-w-lg bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl z-10">
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-800">
          <h2 className="text-base font-semibold text-white">
            {initial ? "Изменить заметку" : "Новая заметка"}
          </h2>
          <button
            onClick={onClose}
            className="text-gray-500 hover:text-gray-300 transition-colors"
          >
            <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && <ErrorBanner message={error} />}

          {/* Type */}
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">Тип</label>
            <div className="flex flex-wrap gap-2">
              {NOTE_TYPES.map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setNoteType(t)}
                  className={clsx(
                    "px-3 py-1 rounded-full text-xs font-medium border transition-colors",
                    noteType === t
                      ? "border-indigo-500 bg-indigo-500/20 text-indigo-300"
                      : "border-gray-700 text-gray-500 hover:border-gray-500 hover:text-gray-300"
                  )}
                >
                  {noteTypeLabel(t)}
                </button>
              ))}
            </div>
          </div>

          {/* Title */}
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">
              Заголовок <span className="text-red-400">*</span>
            </label>
            <input
              required
              maxLength={200}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Что произошло?"
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
            />
          </div>

          {/* Content */}
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">
              Содержание <span className="text-red-400">*</span>
            </label>
            <textarea
              required
              rows={4}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Опишите ваше наблюдение, решение или рассуждение..."
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 resize-none"
            />
          </div>

          {/* Asset + Tags row */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-gray-400 mb-1.5">Актив (необязательно)</label>
              <input
                value={assetSymbol}
                onChange={(e) => setAssetSymbol(e.target.value)}
                placeholder="BTC"
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 uppercase"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-400 mb-1.5">Теги (через запятую)</label>
              <input
                value={tagsRaw}
                onChange={(e) => setTagsRaw(e.target.value)}
                placeholder="momentum, risk"
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500"
              />
            </div>
          </div>

          {/* Review at */}
          <div>
            <label className="block text-xs font-medium text-gray-400 mb-1.5">Запланировать пересмотр (необязательно)</label>
            <input
              type="datetime-local"
              value={reviewAt}
              onChange={(e) => setReviewAt(e.target.value)}
              className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 [color-scheme:dark]"
            />
          </div>

          {/* Actions */}
          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm font-medium text-gray-400 hover:text-gray-200 transition-colors"
            >
              Отмена
            </button>
            <button
              type="submit"
              disabled={saving}
              className="flex items-center gap-2 bg-indigo-600 hover:bg-indigo-500 disabled:bg-indigo-800 disabled:cursor-not-allowed text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
            >
              {saving && <Spinner size="sm" />}
              {initial ? "Сохранить изменения" : "Создать заметку"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── NoteCard ──────────────────────────────────────────────────────────────────

interface NoteCardProps {
  note: DecisionNote;
  onEdit: (note: DecisionNote) => void;
  onDelete: (note: DecisionNote) => void;
  highlight?: boolean;
}

function NoteCard({ note, onEdit, onDelete, highlight }: NoteCardProps) {
  return (
    <div
      className={clsx(
        "bg-gray-900 border rounded-xl p-4 transition-colors",
        highlight ? "border-yellow-500/40 bg-yellow-500/5" : "border-gray-800 hover:border-gray-700"
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center flex-wrap gap-2 mb-1.5">
            <Badge variant={noteTypeVariant(note.note_type)}>{noteTypeLabel(note.note_type)}</Badge>
            {note.asset_symbol && (
              <span className="font-mono text-xs text-indigo-400 bg-indigo-500/10 px-1.5 py-0.5 rounded">
                {note.asset_symbol}
              </span>
            )}
            {note.review_at && new Date(note.review_at) <= new Date() && (
              <span className="flex items-center gap-1 text-xs text-yellow-400">
                <svg className="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
                  <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-12a1 1 0 10-2 0v4a1 1 0 00.293.707l2.828 2.829a1 1 0 101.415-1.415L11 9.586V6z" clipRule="evenodd" />
                </svg>
                Срок пересмотра
              </span>
            )}
          </div>
          <h3 className="text-sm font-semibold text-white truncate">{note.title}</h3>
          <p className="text-xs text-gray-400 mt-1 line-clamp-2 leading-relaxed">{note.content}</p>
          {note.tags && note.tags.length > 0 && (
            <div className="flex flex-wrap gap-1 mt-2">
              {note.tags.map((tag) => (
                <span
                  key={tag}
                  className="text-xs text-gray-500 bg-gray-800 px-1.5 py-0.5 rounded"
                >
                  #{tag}
                </span>
              ))}
            </div>
          )}
        </div>
        <div className="flex flex-col items-end gap-2 shrink-0">
          <span className="text-xs text-gray-600">{fmtDate(note.created_at)}</span>
          <div className="flex items-center gap-1">
            <button
              onClick={() => onEdit(note)}
              className="p-1.5 text-gray-600 hover:text-indigo-400 rounded transition-colors"
              title="Изменить"
            >
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931zm0 0L19.5 7.125" />
              </svg>
            </button>
            <button
              onClick={() => onDelete(note)}
              className="p-1.5 text-gray-600 hover:text-red-400 rounded transition-colors"
              title="Удалить"
            >
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0" />
              </svg>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// ── DeleteConfirm ─────────────────────────────────────────────────────────────

function DeleteConfirm({
  note,
  onConfirm,
  onCancel,
  deleting,
}: {
  note: DecisionNote;
  onConfirm: () => void;
  onCancel: () => void;
  deleting: boolean;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onCancel} />
      <div className="relative w-full max-w-sm bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl z-10 p-6">
        <h3 className="text-base font-semibold text-white mb-2">Удалить заметку?</h3>
        <p className="text-sm text-gray-400 mb-5">
          &ldquo;{note.title}&rdquo; будет удалена навсегда.
        </p>
        <div className="flex justify-end gap-3">
          <button
            onClick={onCancel}
            className="px-4 py-2 text-sm font-medium text-gray-400 hover:text-gray-200 transition-colors"
          >
            Отмена
          </button>
          <button
            onClick={onConfirm}
            disabled={deleting}
            className="flex items-center gap-2 bg-red-600 hover:bg-red-500 disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
          >
            {deleting && <Spinner size="sm" />}
            Удалить
          </button>
        </div>
      </div>
    </div>
  );
}

// ── JournalSkeleton ───────────────────────────────────────────────────────────

function JournalSkeleton() {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-9 w-28 rounded-lg" />
      </div>
      <div className="flex gap-3">
        <Skeleton className="h-9 w-32 rounded-lg" />
        <Skeleton className="h-9 w-32 rounded-lg" />
        <Skeleton className="h-9 w-40 rounded-lg" />
      </div>
      {Array.from({ length: 5 }).map((_, i) => (
        <div key={i} className="bg-gray-900 border border-gray-800 rounded-xl p-4 space-y-2">
          <div className="flex items-center gap-2">
            <Skeleton className="h-5 w-20 rounded-full" />
            <Skeleton className="h-5 w-12 rounded" />
          </div>
          <Skeleton className="h-4 w-3/4" />
          <Skeleton className="h-3 w-full" />
          <Skeleton className="h-3 w-5/6" />
        </div>
      ))}
    </div>
  );
}

// ── page ──────────────────────────────────────────────────────────────────────

export default function JournalPage() {
  const [notes, setNotes] = useState<DecisionNote[]>([]);
  const [reviewDue, setReviewDue] = useState<DecisionNote[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [filterAsset, setFilterAsset] = useState("");
  const [filterType, setFilterType] = useState("");
  const [filterTag, setFilterTag] = useState("");

  // Modal / confirm state
  const [showModal, setShowModal] = useState(false);
  const [editTarget, setEditTarget] = useState<DecisionNote | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DecisionNote | null>(null);
  const [modalSaving, setModalSaving] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadNotes = useCallback(() => {
    setLoading(true);
    setError(null);
    const params = {
      ...(filterAsset.trim() ? { asset_symbol: filterAsset.trim().toUpperCase() } : {}),
      ...(filterType ? { note_type: filterType } : {}),
      ...(filterTag.trim() ? { tag: filterTag.trim().toLowerCase() } : {}),
      limit: 100,
    };
    Promise.all([fetchNotes(params), fetchReviewDue(10)])
      .then(([n, due]) => {
        setNotes(n);
        setReviewDue(due);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Не удалось загрузить заметки"))
      .finally(() => setLoading(false));
  }, [filterAsset, filterType, filterTag]);

  useEffect(() => { loadNotes(); }, [loadNotes]);

  const handleSave = async (data: NoteCreate | NoteUpdate) => {
    setModalSaving(true);
    setModalError(null);
    try {
      if (editTarget) {
        await updateNote(editTarget.id, data as NoteUpdate);
      } else {
        await createNote(data as NoteCreate);
      }
      setShowModal(false);
      setEditTarget(null);
      loadNotes();
    } catch (e: unknown) {
      setModalError(e instanceof Error ? e.message : "Не удалось сохранить заметку");
    } finally {
      setModalSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await deleteNote(deleteTarget.id);
      setDeleteTarget(null);
      loadNotes();
    } catch {
      // ignore — note may already be gone
    } finally {
      setDeleting(false);
    }
  };

  const openCreate = () => {
    setEditTarget(null);
    setModalError(null);
    setShowModal(true);
  };

  const openEdit = (note: DecisionNote) => {
    setEditTarget(note);
    setModalError(null);
    setShowModal(true);
  };

  // Deduplicate review-due IDs from main list to avoid double-rendering
  const reviewDueIds = new Set(reviewDue.map((n) => n.id));

  if (loading) return <JournalSkeleton />;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="text-xl font-bold text-white">Журнал решений</h2>
          <p className="text-sm text-gray-500 mt-0.5">
            Записывайте наблюдения, решения, гипотезы и ошибки.
          </p>
        </div>
        <button
          onClick={openCreate}
          className="flex items-center gap-2 bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
          </svg>
          Новая заметка
        </button>
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Review Due Banner */}
      {reviewDue.length > 0 && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <svg className="w-4 h-4 text-yellow-400" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm1-12a1 1 0 10-2 0v4a1 1 0 00.293.707l2.828 2.829a1 1 0 101.415-1.415L11 9.586V6z" clipRule="evenodd" />
              </svg>
              <span className="text-sm font-semibold text-yellow-400">
                {reviewDue.length} заметок на пересмотр
              </span>
            </div>
          </CardHeader>
          <CardBody className="space-y-2 py-3">
            {reviewDue.map((note) => (
              <NoteCard
                key={note.id}
                note={note}
                onEdit={openEdit}
                onDelete={setDeleteTarget}
                highlight
              />
            ))}
          </CardBody>
        </Card>
      )}

      {/* Filters */}
      <div className="flex flex-wrap gap-3 items-center">
        <input
          value={filterAsset}
          onChange={(e) => setFilterAsset(e.target.value)}
          placeholder="Фильтр по активу…"
          className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 w-36 uppercase"
        />
        <select
          value={filterType}
          onChange={(e) => setFilterType(e.target.value)}
          className="bg-gray-800 border border-gray-700 text-gray-300 text-sm rounded-lg px-3 py-1.5 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 cursor-pointer"
        >
          <option value="">Все типы</option>
          {NOTE_TYPES.map((t) => (
            <option key={t} value={t}>{noteTypeLabel(t)}</option>
          ))}
        </select>
        <input
          value={filterTag}
          onChange={(e) => setFilterTag(e.target.value)}
          placeholder="Фильтр по тегу…"
          className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-sm text-white placeholder-gray-600 focus:outline-none focus:ring-1 focus:ring-indigo-500 focus:border-indigo-500 w-36"
        />
        {(filterAsset || filterType || filterTag) && (
          <button
            onClick={() => { setFilterAsset(""); setFilterType(""); setFilterTag(""); }}
            className="text-xs text-gray-500 hover:text-gray-300 transition-colors"
          >
            Очистить фильтры
          </button>
        )}
        <span className="ml-auto text-xs text-gray-600">{notes.length} заметок</span>
      </div>

      {/* Notes list */}
      {notes.length === 0 ? (
        <EmptyState
          title="Заметок нет"
          description="Начните вести журнал решений. Фиксируйте наблюдения, записывайте решения и документируйте извлечённые уроки."
          action={
            <button
              onClick={openCreate}
              className="bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium px-4 py-2 rounded-lg transition-colors"
            >
              Написать первую заметку
            </button>
          }
        />
      ) : (
        <div className="space-y-3">
          {notes
            .filter((n) => !reviewDueIds.has(n.id))
            .map((note) => (
              <NoteCard
                key={note.id}
                note={note}
                onEdit={openEdit}
                onDelete={setDeleteTarget}
              />
            ))}
          {notes.every((n) => reviewDueIds.has(n.id)) && reviewDue.length > 0 && (
            <p className="text-sm text-gray-600 text-center py-4">
              Все заметки показаны в разделе «Срок пересмотра» выше.
            </p>
          )}
        </div>
      )}

      {/* Modals */}
      {showModal && (
        <NoteModal
          initial={editTarget}
          onSave={handleSave}
          onClose={() => { setShowModal(false); setEditTarget(null); }}
          saving={modalSaving}
          error={modalError}
        />
      )}
      {deleteTarget && (
        <DeleteConfirm
          note={deleteTarget}
          onConfirm={handleDelete}
          onCancel={() => setDeleteTarget(null)}
          deleting={deleting}
        />
      )}
    </div>
  );
}
