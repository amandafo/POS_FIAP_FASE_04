package main

import (
	"context"
	"go.opentelemetry.io/contrib/instrumentation/net/http/otelhttp"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	"go.opentelemetry.io/otel/exporters/otlp/otlpmetric/otlpmetrichttp"
	"go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp"
	"go.opentelemetry.io/otel/metric"
	"go.opentelemetry.io/otel/propagation"
	sdkmetric "go.opentelemetry.io/otel/sdk/metric"
	"go.opentelemetry.io/otel/sdk/resource"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
	"go.opentelemetry.io/otel/trace"
	"log"
	"net/http"
	"os"
	"time"
)

func initTelemetry(name string) func() {
	otel.SetTextMapPropagator(propagation.TraceContext{})
	if os.Getenv("OTEL_EXPORTER_OTLP_ENDPOINT") == "" {
		return func() {}
	}
	c := context.Background()
	res := resource.NewWithAttributes("", attribute.String("service.name", name))
	te, err := otlptracehttp.New(c)
	if err != nil {
		log.Fatal(err)
	}
	tp := sdktrace.NewTracerProvider(sdktrace.WithBatcher(te), sdktrace.WithResource(res))
	otel.SetTracerProvider(tp)
	me, err := otlpmetrichttp.New(c)
	if err != nil {
		log.Fatal(err)
	}
	mp := sdkmetric.NewMeterProvider(sdkmetric.WithResource(res), sdkmetric.WithView(sdkmetric.NewView(sdkmetric.Instrument{Name: "app.http.duration"}, sdkmetric.Stream{Aggregation: sdkmetric.AggregationExplicitBucketHistogram{Boundaries: []float64{0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10}}})), sdkmetric.WithReader(sdkmetric.NewPeriodicReader(me, sdkmetric.WithInterval(5*time.Second))))
	otel.SetMeterProvider(mp)
	return func() {
		ctx, cancel := context.WithTimeout(c, 5*time.Second)
		defer cancel()
		_ = tp.Shutdown(ctx)
		_ = mp.Shutdown(ctx)
	}
}

type statusWriter struct {
	http.ResponseWriter
	status int
}

func (w *statusWriter) WriteHeader(code int) { w.status = code; w.ResponseWriter.WriteHeader(code) }

func observedHandler(name string, next http.Handler) http.Handler {
	counter, _ := otel.Meter(name).Int64Counter("app.http.requests")
	duration, _ := otel.Meter(name).Float64Histogram("app.http.duration", metric.WithUnit("s"))
	inner := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		sw := &statusWriter{ResponseWriter: w, status: 200}
		sc := trace.SpanContextFromContext(r.Context())
		w.Header().Set("X-Trace-ID", sc.TraceID().String())
		next.ServeHTTP(sw, r)
		if r.URL.Path == "/health" {
			return
		}
		attrs := metric.WithAttributes(attribute.String("service_name", name), attribute.Int("status_code", sw.status))
		counter.Add(r.Context(), 1, attrs)
		duration.Record(r.Context(), time.Since(start).Seconds(), attrs)
		log.Printf(`{"service_name":%q,"path":%q,"status_code":%d,"trace_id":%q}`, name, r.URL.Path, sw.status, sc.TraceID().String())
	})
	return otelhttp.NewHandler(inner, name)
}
