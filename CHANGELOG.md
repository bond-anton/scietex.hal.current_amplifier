# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.7.1] - 2026-12-04

### Fixed

- The lazy Overcurrent probe no longer stays disabled for the life of the
  client after a reconnect. An illegal-data-address response (exception 2) still
  latches register 53 absent, but a transport-level failure followed by a
  successful request now clears that latch, so a device that was reflashed while
  unreachable is probed once more. Device exception responses never count as a
  lost connection, and steady-state reads still produce no bus traffic.
