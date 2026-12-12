import { useEffect, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import { searchLocations } from "../api";
import type { LocationOption } from "../types";

interface LocationInputProps {
  id: string;
  label: string;
  placeholder: string;
  value: string;
  onTextChange: (text: string) => void;
  onSelectLocation: (loc: LocationOption) => void;
  accentColor: "emerald" | "rose";
}

export function LocationInput({
  id,
  label,
  placeholder,
  value,
  onTextChange,
  onSelectLocation,
  accentColor,
}: LocationInputProps) {
  const [suggestions, setSuggestions] = useState<LocationOption[]>([]);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const hasTypedRef = useRef(false);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  useEffect(() => {
    if (!hasTypedRef.current) {
      return;
    }

    const trimmed = value.trim();
    if (trimmed.length < 2) {
      setSuggestions([]);
      setOpen(false);
      return;
    }

    const timer = window.setTimeout(async () => {
      setLoading(true);
      try {
        const results = await searchLocations(trimmed);
        if (hasTypedRef.current) {
          setSuggestions(results);
          setActiveIndex(-1);
          setOpen(results.length > 0);
        }
      } finally {
        setLoading(false);
      }
    }, 260);

    return () => window.clearTimeout(timer);
  }, [value]);

  const pickOption = (option: LocationOption) => {
    hasTypedRef.current = false;
    onSelectLocation(option);
    setOpen(false);
    setSuggestions([]);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open || suggestions.length === 0) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % suggestions.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
    } else if (e.key === "Enter" && activeIndex >= 0) {
      e.preventDefault();
      pickOption(suggestions[activeIndex]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  const dotClass = accentColor === "emerald" ? "text-emerald-600" : "text-rose-600";

  return (
    <div ref={containerRef} className="relative">
      <label htmlFor={id} className="block text-xs font-medium text-stone-600 mb-1">
        {label}
      </label>
      <div className="relative">
        <MapPin className={`w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 ${dotClass}`} />
        <input
          id={id}
          type="text"
          value={value}
          onChange={(e) => {
            hasTypedRef.current = true;
            onTextChange(e.target.value);
          }}
          onFocus={() => {
            if (hasTypedRef.current && suggestions.length > 0) setOpen(true);
          }}
          onBlur={() => {
            hasTypedRef.current = false;
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          autoComplete="off"
          className="w-full pl-9 pr-8 py-2 text-sm bg-white border border-stone-300 rounded-lg text-stone-900 placeholder:text-stone-400 focus:outline-none focus:ring-2 focus:ring-sky-600/20 focus:border-sky-600 transition-colors"
        />
        {loading && (
          <span className="absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 border-2 border-stone-300 border-t-stone-600 rounded-full animate-spin" />
        )}
      </div>

      {open && suggestions.length > 0 && (
        <ul
          role="listbox"
          className="absolute z-30 mt-1 w-full bg-white border border-stone-200 rounded-lg shadow-lg max-h-52 overflow-y-auto py-1"
        >
          {suggestions.map((option, idx) => (
            <li
              key={`${option.lat}-${option.lon}-${idx}`}
              role="option"
              aria-selected={idx === activeIndex}
              onMouseDown={(e) => {
                e.preventDefault();
                pickOption(option);
              }}
              className={`px-3 py-2 text-xs cursor-pointer flex items-center justify-between gap-2 ${
                idx === activeIndex ? "bg-sky-50 text-sky-900" : "text-stone-700 hover:bg-stone-50"
              }`}
            >
              <span className="truncate">{option.label}</span>
              <span className="font-mono text-[10px] text-stone-400 shrink-0">
                {option.lat.toFixed(2)}, {option.lon.toFixed(2)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
